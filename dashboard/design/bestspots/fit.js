// T531 copy of dashboard/data/design/picks/fit.js: the levels of today (a control past six 2.45, PG-13 Dec 8) and the
// new kinds of the best-spots options (A: GRADE 2.78, REFINE 2.75, BEST 2.7; B: the spot list 2.7); the built
// "Also:" line is [data-more=names].
// The mockup's fit (not the page's code). It mirrors app.js fit() as built in stage P4a (Dec 6): the highest
// data-cut first, later blocks before earlier ones at one level, a kind of card line (data-group) one unit,
// until the view region no longer overflows; then the second pass puts back, the most important first, any
// dropped unit the view has room for after all, the kinds being one run (once a kind stays dropped, every
// kind dropped before it stays dropped and is not tried), and a counted row only next to its list's drawn
// rows. Cards the fit drops are named on the "Also:" line. The result is left on <html data-fit-cut> (what
// stayed dropped, in the order dropped), <html data-fit-step> (each shrinking block's step, "full" for none) and
// <html data-fit-over> for the capture.
//
// T384 (PG-14, Dec 6): a block with data-shrink (the controls block, in every view that has one) has type steps,
// data-steps "18 16 14 12". Each step is a unit of the fit at the level data-shrink names (8, above every data-cut,
// so the steps go first): taking one writes data-step="16" (etc.) on the block, and the stylesheet re-scopes the
// block's type tokens to that size. The steps of a block are taken largest first and are one run: in the second
// pass they are tried back last (they were taken first), the smallest first, and once one stays, the ones taken
// before it stay too.
//
// MINING_LEVELS is the order of giving way of PICKS.md S1 (with PG-13, Dec 6: the cards' extra lines, the compact
// contract, the goal pane and their row before the controls block; with PG-14: the controls' type steps before
// everything), the numbers app.js writes as data-cut (and, for the steps, as data-shrink). On Mining the fit checks every
// [data-cut] and [data-shrink] against it, and data-steps against CTL_STEPS, and leaves any mismatch on <html
// data-fit-levels> (empty when all agree).
(function () {
  const CTL_STEPS = "18 16 14 12";
  const MINING_LEVELS = [                                      // [what, selector, level, the attribute: cut unless named]
    ["the controls' type steps", '[data-key="ctl"]', 8, "shrink"],
    ["a control past the first six", ".ctl__item", 2.45],
    ["the head's chip", ".chip", 6],
    ["the readings list's foot", ".scan__foot", 5],
    ["the refine pane", ".act__ref", 4],
    ["MOST", '.ofact[data-group="most"]', 2.9],
    ["QUALITY", '.ofact[data-group="quality"]', 2.8],
    ["GRADE (A)", '.ofact[data-group="grade"]', 2.78],
    ["REFINE (A)", '.ofact[data-group="refine"]', 2.75],
    ["BEST (A)", '.ofact[data-group="best"]', 2.7],
    ["the spot list (B)", '.spots[data-group="spots"]', 2.7],
    ["FOUND", '.ofact[data-group="found"]', 2.7],
    ["CRAFTS", '.ofact[data-group="crafts"]', 2.6],
    ["SELL", '.ofact[data-group="sell"]', 2.5],
    ["the compact contract", ".act__main .contract--compact", 2.4],
    ["the goal pane", '[data-key="goal"]', 2.3],
    ["the row that held them", ".act__main", 2.2],
    ["the controls block", '[data-key="ctl"]', 2.15],
    ["the readings list", '[data-key="scan"]', 2],
    ["the 'Place not known' line", '[data-key="scan-note"]', 2],
    ["the look-alike sentence", '[data-key="alike"]', 2],
    ["a card after the first", ".ores__cards > .ore", 1],
  ];
  function checkLevels(host) {
    if (!host.querySelector(".act__hero.ores")) return "";
    const bad = [];
    for (const attr of ["cut", "shrink"]) {
      for (const n of host.querySelectorAll("[data-" + attr + "]")) {
        const e = MINING_LEVELS.find(([, sel, , a]) => (a || "cut") === attr && n.matches(sel));
        if (!e) bad.push("no " + attr + " level for " + n.className);
        else if (+n.dataset[attr] !== e[2]) bad.push(e[0] + " " + n.dataset[attr] + " (should be " + e[2] + ")");
      }
    }
    for (const n of host.querySelectorAll("[data-shrink]")) if (n.dataset.steps !== CTL_STEPS) bad.push("steps " + n.dataset.steps);
    const ctl = host.querySelector('[data-key="ctl"]');
    if (ctl && ctl.dataset.shrink === undefined) bad.push("the controls block has no data-shrink");
    return bad.join(" | ");
  }
  // app.js fitFigures(), mirrored: a row of scan figures steps down together until each fits its column
  // (round 1's mockup lacked it, so "25,800" was painted past its card: review RD1 finding 6)
  function fitFigures(host) {
    for (const row of host.querySelectorAll(".reads")) {
      const figs = Array.from(row.querySelectorAll(".read__fig"));
      for (const n of figs) n.style.fontSize = "";
      let ratio = 1;
      for (const n of figs) if (n.clientWidth > 0 && n.scrollWidth > n.clientWidth) ratio = Math.min(ratio, n.clientWidth / n.scrollWidth);
      if (ratio < 1) {
        const fs = parseFloat(getComputedStyle(figs[0]).fontSize) || 18;
        for (const n of figs) n.style.fontSize = Math.max(18, Math.floor(fs * ratio)) + "px";
      }
    }
  }
  // a stand-in for the built "N more" lines: rows the fit drops are counted on their block's [data-more] line
  function counts(host) {
    for (const m of host.querySelectorAll("[data-more]:not([data-more=\"names\"])")) {
      const n = m.closest("section, .blk").querySelectorAll("[data-row].is-cut").length;
      m.hidden = n === 0; m.textContent = n ? (m.dataset.more === "below" ? "+ " + n + " more" : "and " + n + " more") : "";
    }
  }
  function fit() {
    const v = document.getElementById("view"), host = document.getElementById("view-host");
    if (!v || !host) return;
    document.documentElement.dataset.fitLevels = checkLevels(host);
    const cuts = Array.from(host.querySelectorAll("[data-cut]"));
    cuts.forEach((n) => n.classList.remove("is-cut"));
    const shrinks = Array.from(host.querySelectorAll("[data-shrink]"));
    shrinks.forEach((b) => delete b.dataset.step);              // every fit starts at the block's own size
    const at = new Map(cuts.map((n, i) => [n, i]));
    // a type step: {block, size, prev (the step before it, null for the first), k (its place in data-steps)}
    const steps = [];
    for (const b of shrinks) {
      const sizes = (b.dataset.steps || "").split(/\s+/).filter(Boolean);
      sizes.forEach((s, k) => steps.push({ step: true, block: b, size: s, prev: k ? sizes[k - 1] : null, k: k, level: +b.dataset.shrink }));
    }
    const lv = (x) => (x.step ? x.level : +x.dataset.cut);
    const pos = (x) => (x.step ? (at.has(x.block) ? at.get(x.block) : -1) : at.get(x));
    // the highest level first; at one level, a block's own steps largest first, else later before earlier
    const order = cuts.concat(steps).sort((a, b) => (lv(b) - lv(a))
      || (a.step && b.step && a.block === b.block ? a.k - b.k : pos(b) - pos(a)));
    const also = host.querySelector('[data-more="names"]');
    const base = also ? JSON.parse(also.dataset.base || "[]") : [];
    const setAlso = () => {
      if (!also) return;
      const names = base.concat(Array.from(host.querySelectorAll(".ore.is-cut[data-name]")).map((n) => n.dataset.name));
      also.hidden = names.length === 0;
      also.textContent = names.length ? "Also: " + names.join(", ") : "";
    };
    const refresh = () => { setAlso(); counts(host); fitFigures(host); };
    refresh();
    const over = () => v.scrollHeight > v.clientHeight + 1;
    // a unit: one block, a kind of card line on every card at once (no card keeps a line its neighbour lost), or a
    // type step of a block that shrinks
    const unitOf = (n) => (n.step ? [n] : n.dataset.group ? cuts.filter((g) => g.dataset.group === n.dataset.group) : [n]);
    const isStep = (u) => !!u[0].step;
    const isKind = (u) => !isStep(u) && !!u[0].dataset.group;
    const setStep = (x, on) => {
      const s = on ? x.size : x.prev;
      if (s) x.block.dataset.step = s; else delete x.block.dataset.step;
    };
    const mark = (u, on) => { u.forEach((g) => (g.step ? setStep(g, on) : g.classList.toggle("is-cut", on))); refresh(); };
    const dropped = [];
    if (over()) {
      for (const n of order) {
        if (!n.step && n.classList.contains("is-cut")) continue; // went with its kind
        const u = unitOf(n);
        mark(u, true);
        dropped.push(u);
        if (!over()) break;
      }
      // the second pass: the last unit dropped stays; from the one before it back to the first, put each back,
      // and drop it again (and hold its run) if the view no longer fits
      let kindHeld = false;
      const stepHeld = new Set();                                // blocks whose steps stay from here on (one run)
      const held = new Set();                                    // lists whose counted rows stay cut from here on
      const isRow = (u) => !isStep(u) && u[0].dataset.row !== undefined;
      const hold = (u) => { if (isStep(u)) stepHeld.add(u[0].block); else if (isKind(u)) kindHeld = true; if (isRow(u)) held.add(u[0].parentNode); };
      if (dropped.length) hold(dropped[dropped.length - 1]);
      for (let i = dropped.length - 2; i >= 0; i--) {
        const u = dropped[i];
        if (isStep(u) ? stepHeld.has(u[0].block) : isKind(u) ? kindHeld : (isRow(u) && held.has(u[0].parentNode))) continue;
        mark(u, false);
        if (over()) { mark(u, true); hold(u); }
      }
    }
    const name = (u) => u[0].dataset.group || u[0].dataset.key || u[0].className.replace(" is-cut", "");
    document.documentElement.dataset.fitCut = dropped.filter((u) => !isStep(u) && u[0].classList.contains("is-cut")).map(name).join(" | ");
    document.documentElement.dataset.fitStep = shrinks.map((b) => b.dataset.step || "full").join(" ");
    document.documentElement.dataset.fitOver = over() ? "1" : "0";
  }
  window.d1fit = fit;
  window.addEventListener("load", fit);
  window.addEventListener("resize", fit);
})();
