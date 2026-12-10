/* T549 mockup (Designer, 2026-12-09): the MODULES line, drawn into the built page of a test instance.

   Not the page's code. A script run ahead of the page (Page.addScriptToEvaluateOnNewDocument, with the
   page's content policy bypassed for the mockup's stylesheet): it watches the view and the ore table, and
   adds the line to every Mining card and to the ore table's open row, as app.js would draw it, with the
   kind's attributes (data-group "modules", data-cut the level) so that the page's own fit() drops and
   puts it back. The capture script then changes the view region's size by a pixel and back, which runs
   the page's fit with the line in place.

   window.__modules: {ore name: block} (the block of PLAN.md 6.4, invented values); an ore missing from it
   is the unknown state (null). window.__modVariant: "A" (the line across the card) or "B" (the ladder
   under SELL); "T" draws nothing (today). window.__modLevel: the kind's data-cut.

   How a build would word it (the block carries no words): modWords(m) below. */
(function () {
  if (window.__modInstalled) return;
  window.__modInstalled = true;
  window.__modVariant = window.__modVariant || "A";
  window.__modLevel = window.__modLevel || 2.65;
  window.__modules = window.__modules || {};

  const el = (tag, cls, ...kids) => {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    for (const k of kids.flat(3)) if (k !== null && k !== undefined && k !== false) n.append(k);
    return n;
  };
  const r1 = (x) => (Math.round(x * 10) / 10).toFixed(1);
  const pairText = (mods) => mods.join(" + ");
  const VEHICLE = "a ROC";

  /* A pair as drawn: the names joined by " + ", a FIRED tag after each fired name; two of one name both
     fired carry one tag, after the pair. */
  function pairNodes(mods, fire) {
    const fired = Array.isArray(fire) ? fire.slice() : [];
    const twins = mods.length === 2 && mods[0] === mods[1];
    if (twins && fired.filter((f) => f === mods[0]).length >= 2) {
      return [el("span", "omod__pair", pairText(mods)), " ", el("span", "omod__fire", "Fired")];
    }
    const out = [];
    mods.forEach((m, i) => {
      if (i) out.push(" + ");
      out.push(el("span", "omod__pair", m));
      const k = fired.indexOf(m);
      if (k >= 0) { fired.splice(k, 1); out.push(" ", el("span", "omod__fire", "Fired")); }
    });
    return out;
  }
  function rungTitle(r) {
    const f = Array.isArray(r.fire) && r.fire.length;
    const which = !f ? " (always on)" : r.fire.length === r.modules.length ? ", fired," : " (" + r.fire.join(" and ") + " fired)";
    return pairText(r.modules) + which + " breaks a rock " + r1(r.ratio) + " times as heavy";
  }

  /* The words of a block: {kind, title, set, rungs}. kind: "ship" | "none" | "unknown". */
  function modWords(m) {
    if (m === null || m === undefined || typeof m !== "object") {
      return { kind: "unknown", title: "Not known: the module table has no entry for this ore, or it did not load" };
    }
    if (m.mode === "hand") return { kind: "none", how: "mined by hand", title: "Mined by hand, not with the ship laser: no module applies" };
    if (m.mode === "vehicle") return { kind: "none", how: "mined with " + VEHICLE, title: "Mined with a ROC or ATLS GEO, not with the ship laser: no module applies" };
    const set = Array.isArray(m.setup) ? m.setup : [];
    const rungs = (Array.isArray(m.harder) ? m.harder : []).slice(0, 2);
    let title = "Fit " + pairText(set) + (typeof m.reach === "number" ? ": it breaks a rock to " + Math.round(m.reach / 100) * 100 + " mass" : "") + ".";
    if (rungs.length) title += " If a rock reads impossible: " + rungs.map(rungTitle).join("; then ") + ", against two Rieger-C3.";
    if (m.gadget && m.gadget.name) title += " A " + m.gadget.name + " on the rock: " + r1(m.gadget.ratio).replace(/\.0$/, "") + " times.";
    return { kind: "ship", set: set, reach: typeof m.reach === "number" ? m.reach : null, rungs: rungs, title: title };
  }
  window.__modWords = modWords;

  const reachText = (x) => "to " + (Math.round(x / 100) * 100).toLocaleString("en-US") + " mass";

  /* The value. form "line": one line, the set first, then each rung whole, a rung that does not fit
     going out of sight, the last first. form "ladder": the set on its line, each rung on a line of its
     own under it, a quiet lead before each ("if impossible", "then"). */
  function modValue(w, form) {
    const v = el("span", "omod__v omod__v--" + form);
    v.title = w.title;
    if (w.kind === "unknown") { v.append(el("b", "omod__set", "?")); return v; }
    if (w.kind === "none") { v.append(el("span", "omod__set", el("b", "", "None"), " ", el("span", "bq", w.how))); return v; }
    const set = el("span", "omod__set", el("b", "", pairText(w.set)), w.reach !== null ? [" ", el("span", "bq num", reachText(w.reach))] : null);
    v.append(set);
    w.rungs.forEach((r, i) => {
      const lead = form === "ladder" ? el("span", "omod__lead bq", i ? "then" : "if impossible")
                                     : (i ? el("span", "bq", "·") : el("span", "bq", "if impossible:"));
      const body = [pairNodes(r.modules, r.fire), " ", el("b", "num omod__x", "×" + r1(r.ratio))];
      v.append(el("span", "omod__rung", lead, " ", body));
    });
    return v;
  }

  function modFact(name, form, level) {
    const w = modWords(Object.prototype.hasOwnProperty.call(window.__modules, name) ? window.__modules[name] : null);
    const n = el("div", "ofact omod omod--" + form, el("dt", "", "Modules"), el("dd", "", modValue(w, form)));
    n.dataset.group = "modules";
    n.dataset.cut = String(level);
    return n;
  }

  function cardName(card) {
    const h = card.querySelector(".ore__name");
    return h ? h.textContent : "";
  }

  function drawCard(card) {
    const variant = window.__modVariant;
    card.dataset.mod = variant;
    if (variant === "T") return;
    const half = card.classList.contains("ore--half");
    const name = cardName(card);
    let facts = card.querySelector(":scope > .ofacts");
    if (!facts) { facts = el("dl", "ofacts"); card.append(facts); }
    const cols = facts.querySelectorAll(":scope > .ofacts__col");
    const hasFirst = cols.length && cols[0].querySelector('[data-group="sell"], [data-group="best"], [data-group="found"]');
    const level = window.__modLevel;
    if (half || variant === "B") {
      // B, and every half card: in the first column, after SELL (and BEST on a half card)
      const form = half ? "line" : "ladder";
      let col = hasFirst ? cols[0] : null;
      if (!col) { col = el("div", "ofacts__col"); facts.insertBefore(col, facts.firstChild); }
      col.append(modFact(name, form, level));
    } else {
      // A: a line across the card, under the two columns, above the spot list
      const wide = el("div", "ofacts__col omod__across", modFact(name, "line", level));
      const list = facts.querySelector(":scope > .bsl");
      facts.insertBefore(wide, list || null);
    }
  }

  function drawRow(row) {
    row.dataset.mod = "1";
    if (window.__modVariant === "T") return;
    const name = row.dataset.id || "";
    const w = modWords(Object.prototype.hasOwnProperty.call(window.__modules, name) ? window.__modules[name] : null);
    const line = el("div", "omod omod--row", el("span", "cap omod__k", "Modules"), modValue(w, "line"));
    const list = row.querySelector(":scope > .bsl");
    if (list) list.after(line); else row.append(line);
  }

  function scan() {
    for (const card of document.querySelectorAll(".ores__cards > .ore")) {
      if (card.dataset.mod !== window.__modVariant) {
        for (const n of card.querySelectorAll(".omod, .omod__across")) n.remove();
        drawCard(card);
      }
    }
    for (const row of document.querySelectorAll(".orow")) {
      const open = row.classList.contains("orow--open");
      if (!open) {
        if (row.dataset.mod) { for (const n of row.querySelectorAll(":scope > .omod")) n.remove(); delete row.dataset.mod; }
      } else if (!row.dataset.mod) drawRow(row);
    }
  }
  window.__modRedo = function () {
    for (const n of document.querySelectorAll(".omod, .omod__across")) n.remove();
    for (const n of document.querySelectorAll("[data-mod]")) delete n.dataset.mod;
    scan();
  };

  let busy = false;
  const mo = new MutationObserver(() => {
    if (busy) return;
    busy = true;
    try { scan(); } finally { busy = false; mo.takeRecords(); }
  });
  function start() {
    if (window.__modCSS) {
      const s = document.createElement("style");
      s.id = "omod-css";
      s.textContent = window.__modCSS;
      document.head.append(s);
    }
    mo.observe(document.body, { childList: true, subtree: true, attributes: true, attributeFilter: ["class"] });
    scan();
  }
  if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
  else start();
})();
