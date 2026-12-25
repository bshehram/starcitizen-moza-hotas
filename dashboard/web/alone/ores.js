  /* ---- the ores on a page of their own (tools/pages.py puts this after the parts cut out of app.js; the look is T1164's design).
     The table is the dashboard's ore table; what is this page's own: the place picked in the bar (alone.bar), the mode, the
     search, the open ore, the groups' heads and what an open ore says under its best spots. Nothing here moves with time. */
  const oreMods = () => null;              // the dashboard's MODULES line under an open row: one player's laser, not on this page
  const oxCat = DATA.catalog, oxSpots = new Map(), oxModes = Object.keys(ORE_MODES);

  /* A place's name but for its last word, where more than two fields or stations of its group share it: "HUR" of "HUR L1" to
     "HUR L5". Such names stand once behind the part they share. */
  function oxStem(x, all) {
    const cut = (y) => (y.kind === "field" || y.kind === "station") && /^(.*\S) \S+$/.exec(y.name), m = cut(x);
    return m && all.filter((y) => { const o = cut(y); return o && o[1] === m[1]; }).length > 2 ? m[1] : null;
  }
  for (const s of oxCat.places) for (const g of s.groups) for (const x of g.spots) oxSpots.set(x.spot, { ...x, system: s.system, body: g.body, stem: oxStem(x, g.spots) });

  /* The table's spec, less what this page has not: the tick boxes, and the price column, which would stand empty (the build
     lets no price in). A cell and a head carry their column's name for ores.css, and "Here" says what it shows: the odds. */
  const OX_NAME = { mode: "mode", rock: "rock", found: "found", refine: "ref", crafts: "crafts" }, OX_FIELD = { ...OX_NAME, rock: "one" };
  const oxSpec = { ...ORE_TABLE, ticks: false,
    columns: ORE_TABLE.columns.filter((c) => c.key !== "price").map((c) => ({ ...c,
      hcls: c.hcls + " colh--" + c.key,
      ccls: c.ccls + (/\borow__wide\b/.test(c.ccls) ? " orow__" + OX_NAME[c.key] : ""),
      ...(c.key === "here" ? { head: "Odds", when: () => !!oxS.spot } : null),
      ...(c.line2 ? { line2: { ...c.line2, hcls: "colh2-" + OX_FIELD[c.key], label: c.key === "refine" ? c.head : c.line2.label } } : null) })),
    lines: (r) => { const hits = oxS.q ? oxAsk(oxS.q).hits(r) : []; return hits.length ? h("p", "oxh num", "Reads ", hits.map((x, i) => [i ? " · " : null, h("b", "", oxNumber(x)), ", " + oxRocks(x)])) : null; },
    under: (r, ctx) => (oreIsOpen(r, ctx) ? add(oreUnder(r, ctx), [oxRest(r, oreSpots(r, ctx))]) : null) };
  const OX_SAY = ["Pick a place to see what is there, and at what odds.", "The numbers are what the scanner shows: for one rock, and for the likeliest cluster (×2: two rocks)."];
  const OX_FIND = ["Find an ore or a scan number", "Find an ore"];
  const oxS = { spot: null, mode: null, q: "", open: null, sort: null }, oxUi = {};

  const oxCount = (n, one) => n + " " + one + (n === 1 ? "" : "s");
  const oxCtx = () => ({ spot: oxS.spot, steps: [], system: oxS.spot ? oxSpots.get(oxS.spot).system : null, picked: null, mods: null, open: oxS.open });

  // what a place is, in words
  function oxKind(x) {
    const many = /\((\d+)\)$/.exec(x.name), of = ", " + x.system;            // a group of them says how many in its name
    if (x.kind === "moon") return "Moon of " + x.body + of;
    if (x.kind === "field" && x.body) return "Asteroid field at " + x.body + "’s " + x.name.split(" ").pop() + of;
    if (many) return oxCount(Number(many[1]), /\bbases\b/.test(x.name) ? "asteroid base" : "station") + of;
    return ({ planet: "Planet", belt: "Asteroid belt", field: "Asteroid field", station: "Station" }[x.kind] || x.kind.charAt(0).toUpperCase() + x.kind.slice(1)) + of;
  }
  function oxRuns(xs, of) {                // what goes together under one word, in the order it first comes
    const m = new Map();
    for (const x of xs) { const w = of(x); if (!m.has(w)) m.set(w, []); m.get(w).push(x); }
    return [...m];
  }
  /* Under an open ore's best spots: every other place it is found at, by system, the picked place's own first, and there by the
     odds. Where all have the same, they stand once in the head. */
  function oxRest(r, bs) {
    const top = new Set(bs.spots.map((s) => s.spot)), left = Object.keys(r.at).filter((k) => !top.has(k) && oxSpots.has(k)).sort((a, b) => r.at[b].share - r.at[a].share);
    if (!left.length) return null;
    const odds = (k) => r.at[k].text, one = left.every((k) => odds(k) === odds(left[0])) ? odds(left[0]) : null, all = oxCat.places.map((p) => p.system);
    const systems = oxRuns(left, (k) => oxSpots.get(k).system).sort((a, b) => (b[0] === bs.system) - (a[0] === bs.system) || all.indexOf(a[0]) - all.indexOf(b[0]));
    const names = (ks) => oxRuns(ks, (k) => oxSpots.get(k).stem || k).map(([stem, xs]) => h("span", "osp__p", oxSpots.get(xs[0]).name, xs.slice(1).map((k) => " " + oxSpots.get(k).name.slice(stem.length + 1))));
    return h("div", "osp",
      h("p", "osp__h", h("span", "cap", left.length === 1 ? "One more" : left.length + " more"), one ? h("span", "bsl__n num", one + (left.length === 1 ? "" : " each")) : null),
      h("div", "osp__l" + (one ? "" : " osp__l--odds"), systems.map(([system, ks]) => oxRuns(ks, odds).map(([share, xs], i) =>
        [i ? null : h("span", "osp__sys", system), one ? null : h("b", "num", share), h("span", "osp__n", names(xs))]))));
  }

  // ---- the picker: a planet with its moons on a line, the fields at its L-points on the next
  function oxPlace(x, words) {
    const b = h("button", "oxp__b" + (x && x.kind === "planet" ? " oxp__b--planet" : ""), words);
    b.type = "button";
    b.dataset.spot = x ? x.spot : "";
    if (x && words !== x.name) b.setAttribute("aria-label", x.name);
    b.addEventListener("click", () => { oxUi.bar.shut(); oxUi.bar.text(""); oxSet({ spot: x ? x.spot : null, q: "", open: null }, true); });
    return b;
  }
  function oxGroup(g) {
    const first = g.body && !g.spots.some((x) => x.kind === "planet") ? [h("span", "oxp__no", g.body)] : [], runs = [];
    for (const [stem, xs] of oxRuns(g.spots, (x) => oxSpots.get(x.spot).stem)) {
      if (stem === null) first.push(xs.map((x) => oxPlace(x, x.name)));
      else runs.push(h("div", "oxp__fam oxp__fam--run", h("span", "oxp__no", stem), xs.map((x) => oxPlace(x, x.name.slice(stem.length + 1)))));
    }
    return h("div", "oxp__grp", first.length ? h("div", "oxp__fam", first) : null, runs);
  }

  // ---- the list
  function oxHead(words, n, tail) {
    return h("div", "ox__hh", h("h3", "cap", words, h("span", "ox__cnt", n + (tail && n !== "1" ? ", " + tail : ""))));
  }
  function oxGroupHead(k, rows, at) {
    const n = String(rows.length), roc = rows.some((r) => r.mode === "ROC"), hand = rows.some((r) => r.mode === "Hand");
    if (k === "nowhere") return oxHead("Nowhere", "no place known in the game’s files");
    if (k === "away") return oxHead("Not here", n, "the rarest first");
    if (k === "ship") return oxHead("By ship", n, at ? "the best odds first" : "the rarest first");
    return oxHead(roc && hand ? "ROC and hand" : roc ? "By ROC" : "By hand", n, at ? "the best odds first" : "by name");
  }
  /* What is asked for: a piece of an ore's name, or a number off the ship's scanner, with its comma or without, from its third digit
     on. A number that some ore reads is asked for whole; one that none reads may still be being typed, so what begins like it is
     found. `few`: one or two digits, which say nothing yet. The numbers of each ore are the data's own (`scan`: [number, rocks],
     rocks 0 for one that stands alone and reads another number; tools/alone/ores.py). */
  function oxAsk(q) {
    const digits = /^\d[\d,. ]*$/.test(q) ? q.replace(/\D/g, "") : null, few = digits !== null && digits.length < 3;
    if (digits === null || few) return { digits: digits, few: few, whole: false, hits: () => [] };
    const whole = oxCat.ores.some((r) => r.scan.some((x) => String(x[0]) === digits));
    return { digits: digits, few: false, whole: whole, hits: (r) => r.scan.filter((x) => (whole ? String(x[0]) === digits : String(x[0]).startsWith(digits))) };
  }
  const oxFigure = (n) => String(n).replace(/\B(?=(\d{3})+$)/g, ",");
  const oxNumber = (x) => oxFigure(x[0]) + (x[1] ? " ×" + x[1] : "");
  const oxRocks = (x) => (x[1] === 0 ? "one rock on its own" : x[1] === 1 ? "one rock" : (["two", "three", "four", "five", "six", "seven", "eight", "nine"][x[1] - 2] || x[1]) + " rocks");
  function oxFound(rows) {                 // what the search found, in the chips' place
    const ask = oxAsk(oxS.q), n = ask.digits === null || ask.few ? null : oxFigure(ask.digits);
    if (ask.few) return ["A scan number from its third digit on"];
    if (!rows.length) return [n === null ? "No ore for “" + oxS.q + "”" : "No ore reads " + n];
    const all = n === null ? [] : rows.flatMap((r) => ask.hits(r).map((x) => [r, x]));
    if (all.length === 1) return [h("b", "", oxNumber(all[0][1])), ": " + all[0][0].ore + ", " + oxRocks(all[0][1])];
    return [h("b", "", oxCount(rows.length, "ore")), n === null ? " for “" + oxS.q + "”" : (rows.length === 1 ? " reads " : " read ") + n + (ask.whole ? "" : "…")];
  }
  const oxGroupOf = (r, ctx) => (r.pickable !== true ? "nowhere" : ctx.spot && !oreHere(r, ctx) ? "away" : r.mode === "Ship" ? "ship" : "other");
  // a search looks at every ore, whatever the mode; an ore that is not at the place stays, after the others
  function oxRows(q) {
    const ask = oxAsk(q);
    return oxCat.ores.filter((r) => (!q ? !oxS.mode || r.mode === oxS.mode : ask.few || (ask.digits === null ? r.ore.toLowerCase().includes(q.toLowerCase()) : ask.hits(r).length > 0)));
  }
  function oxList(rows, at, ctx) {
    if (!rows.length) return [h("p", "ox__none", oxAsk(oxS.q).digits === null ? "Try fewer letters: the names are the game’s own." : "Every ore was looked at, for one rock and for each size of cluster in the game’s files.")];
    const tb = otabTable(oxSpec, rows, { sort: oxS.sort, draft: [], refused: null, keep: null }, ctx, { sort: oxSort }), here = rows.filter((r) => oreHere(r, ctx)).length;
    for (const { el, r } of tb.items) {
      const name = el.querySelector(".orow__ore");
      el.classList.toggle("orow--here", !!oreHere(r, ctx));
      if (!oreSpots(r, ctx)) continue;
      name.tabIndex = 0;
      name.setAttribute("role", "button");
      name.setAttribute("aria-expanded", String(oxS.open === r.ore));
    }
    if (!oxS.sort) for (const [k, its] of oxRuns(tb.items, (it) => oxGroupOf(it.r, ctx))) its[0].el.before(oxGroupHead(k, its.map((it) => it.r), at));   // while the order is the table's own
    if (at && !here) tb.rows.prepend(h("p", "ox__none", oxS.q ? "Not at " + at.name + "." : "No " + (oxS.mode === "Hand" ? "hand-mined" : oxS.mode) + " ore at " + at.name + ". Where each is found:"));
    // a phone has no heads over the columns: what the numbers are stands in a line of its own
    return [h("div", "oax", h("span", "", at ? oxCount(here, "ore") + " here" : oxCount(rows.length, "ore")), h("span", "", "Scanner"), at ? h("span", "oax__o", "Odds") : null),
            h("div", "ox__tab", tb.heads, tb.rows)];
  }
  function oxDraw() {
    const at = oxS.spot ? oxSpots.get(oxS.spot) : null, ctx = oxCtx(), rows = oxRows(oxS.q);
    if (oxS.sort && oxS.sort.key === "here" && !at) oxS.sort = null;           // no place, no odds to sort by
    oxUi.bar.at(at ? at.name : "Any place", !at);
    oxUi.root.classList.toggle("has-place", !!at);
    setText(oxUi.name, at ? at.name : "Every ore");
    oxUi.say.replaceChildren(...(at ? [oxKind(at)] : oxS.q ? OX_SAY.slice(1) : OX_SAY).map((x) => h("p", "", x)));
    for (const b of oxUi.places) {                                             // of the mode picked nothing is there: quiet, and still to be picked
      const k = b.dataset.spot;
      b.classList.toggle("is-on", k === (oxS.spot || ""));
      b.setAttribute("aria-pressed", String(k === (oxS.spot || "")));
      b.classList.toggle("is-none", !!k && !!oxS.mode && !oxCat.ores.some((r) => r.mode === oxS.mode && r.at[k]));
    }
    for (const [m, box, n] of oxUi.chips) {
      box.checked = m === oxS.mode;
      setText(n, String(oxCat.ores.filter((r) => (!m || r.mode === m) && (!at || oreHere(r, ctx))).length));
    }
    oxUi.found.replaceChildren(...(oxS.q ? oxFound(rows) : []));
    oxUi.modes.hidden = !!oxS.q;
    oxUi.search.hidden = !oxS.q;
    oxUi.list.replaceChildren(...oxList(rows, at, ctx));
  }

  // ---- what a press does
  const oxRow = (ore) => Array.from(oxUi.list.querySelectorAll(".orow")).find((n) => n.dataset.id === ore);
  function oxSet(x, head) {                // `head`: a new choice, so the list is seen from its head
    Object.assign(oxS, x);
    guarded("ores", oxDraw);
    const low = (s) => (s ? s.toLowerCase() : null);
    alone.address.set(oxS.spot || low(oxS.open), { mode: low(oxS.mode), open: oxS.spot ? low(oxS.open) : null });
    const bar = oxUi.bar.node.getBoundingClientRect();
    if (head && oxUi.main.getBoundingClientRect().top < (alone.layout() === "landscape" ? 0 : bar.bottom)) alone.top(oxUi.main, oxStill());
  }
  const oxStill = () => (alone.layout() === "portrait" ? oxUi.bar.node.offsetHeight : 0);      // the bar stays at the top there too; alone.top knows a phone's
  function oxSort(c) {                     // a press on the column the list is sorted by turns it round
    const now = otabMarked(oxSpec, oxS, oxCtx());
    oxSet({ sort: { key: c.key, dir: now && now.key === c.key ? -now.dir : c.dir } });
  }
  function oxOpen(row, keys) {             // an ore opens, one at a time; its line stays where it is, whatever closes above it
    const ore = row.dataset.id, y = row.getBoundingClientRect().top;
    oxSet({ open: oxS.open === ore ? null : ore });
    window.scrollBy(0, oxRow(ore).getBoundingClientRect().top - y);
    if (keys) oxRow(ore).querySelector(".orow__ore").focus({ preventScroll: true });
  }
  function oxQuery(q) {                    // one ore left: its spots at once
    const rows = q ? oxRows(q) : [];
    oxSet({ q: q, open: rows.length === 1 ? rows[0].ore : null }, true);
  }
  // the address: #daymar picks that place, #taranite opens that ore; mode=roc; beside a place open=taranite
  function oxRead() {
    const first = alone.address.first, mode = alone.address.get("mode"), ore = (s) => { const r = oxCat.ores.find((x) => x.ore.toLowerCase() === s); return r ? r.ore : null; };
    Object.assign(oxS, { spot: oxSpots.has(first) ? first : null, mode: oxModes.find((m) => m.toLowerCase() === mode) || null, q: "", open: ore(first) || ore(alone.address.get("open")) });
    oxUi.bar.text("");
    guarded("ores", oxDraw);
    guarded("ores", oxFit);
  }
  function oxShow() {                      // an ore the address opened further down than the window reaches
    const row = oxS.open && oxRow(oxS.open);
    if (row && row.getBoundingClientRect().bottom > window.innerHeight) alone.top(row, oxStill() + 2 * row.querySelector(".orow__ore").offsetHeight + 8);
  }

  function oxFit() {                       // the empty box says what it takes, in as many words as it has room for
    const box = oxUi.bar.node.querySelector("input");
    if (box.value) return;
    box.value = OX_FIND[0];
    const fits = box.scrollWidth <= box.clientWidth;
    box.value = "";
    box.placeholder = OX_FIND[fits ? 0 : 1];
  }

  function oxBuild() {
    const own = (e) => { const row = e.target.closest(".orow"); return row && row.querySelector(".ochev") && !e.target.closest(".bsl, .osp, .orow__line2") ? row : null; };
    oxUi.root = alone.root;
    oxUi.bar = alone.bar({ pick: "Pick a place", find: OX_FIND[0], query: oxQuery });
    const any = oxPlace(null, "Any place");
    any.classList.add("oxp__any");
    oxUi.bar.panel.append(any, ...oxCat.places.map((s) => h("div", "oxp__sys", h("h3", "cap", s.system), h("div", "oxp__fams", s.groups.map(oxGroup)))));
    oxUi.places = Array.from(oxUi.bar.panel.querySelectorAll(".oxp__b"));
    oxUi.name = h("h2", "ox__name", "");
    oxUi.say = h("div", "ox__say");
    oxUi.chips = [null].concat(oxModes).map((m) => {
      const box = h("input", ""), n = h("small", "num", ""), chip = h("label", "seg__b", box, m || "All", n);
      box.type = "radio";
      box.name = "ox-mode";
      box.addEventListener("change", () => oxSet({ mode: m, open: null }, true));
      return [m, box, n, chip];
    });
    oxUi.modes = h("div", "seg", oxUi.chips.map((x) => x[3]));
    oxUi.found = h("p", "ox__found");
    const clear = h("button", "pbtn pbtn--sm pbtn--quiet", icon("x"), "Clear");
    clear.type = "button";
    clear.addEventListener("click", () => { oxUi.bar.text(""); oxQuery(""); });
    oxUi.search = h("div", "ox__search", oxUi.found, clear);
    oxUi.list = h("div", "ox__list");
    oxUi.list.addEventListener("click", (e) => { const row = own(e); if (row && !String(window.getSelection())) guarded("ores", () => oxOpen(row)); });
    oxUi.list.addEventListener("keydown", (e) => { if ((e.key === "Enter" || e.key === " ") && e.target.matches(".orow__ore")) { e.preventDefault(); guarded("ores", () => oxOpen(own(e), true)); } });
    oxUi.main = h("section", "ox__main frame", h("div", "ox__h", oxUi.name, oxUi.say), h("div", "ox__bar", oxUi.modes, oxUi.search), oxUi.list);
    oxUi.root.append(h("div", "ox", h("div", "ox__side", oxUi.bar.node), oxUi.main));
    window.addEventListener("resize", () => guarded("ores", oxFit));
  }
  oxBuild();
  oxRead();
  alone.address.on(() => { oxRead(); oxShow(); });
  if (!history.state) oxShow();            // a link just opened; one loaded again comes back to where the page stood (host.js)
