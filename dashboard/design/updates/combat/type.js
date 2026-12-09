// The mockup's text fit (not the page's code). It mirrors plan T390 §5 "The mechanism": fitText() and
// wholeLead() as written there, run before the height fit (fit.js, the picks stand-in of app.js fit()),
// and growLeads() after it when the height fit dropped something. Mockup-only extra: a lead with
// data-force-size / data-force-lines is drawn at that token and on those lines, to show a choice the
// rule does not make (the brief's "both ways" pairs).
(function () {
  "use strict";
  const LEADS = Object.freeze({
    name:     { floor: "2xl", max: (built) => Math.max(built, 2) },
    sentence: { floor: "xl",  max: (built) => built + 1 },
    cell:     { floor: "m",   max: (built) => built + 1 },   // CB-D: Combat's ship name (app.js LEADS)
  });
  const LEAD_TOKENS = ["5xl", "4xl", "3xl", "2xl", "xl", "l", "m"];
  const host = () => document.getElementById("view-host");
  const overflows = () => { const v = document.getElementById("view"); return v.scrollHeight > v.clientHeight + 1; };

  function wholeLead(n) {
    if (n.dataset.lines === "1") {
      const r = document.createRange(); r.selectNodeContents(n);
      return r.getBoundingClientRect().width <= n.getBoundingClientRect().width;
    }
    const cs = getComputedStyle(n), lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2;
    return n.scrollHeight - n.clientHeight < lh / 2;
  }

  function fitText() {
    for (const n of host().querySelectorAll(".lead")) {
      const role = LEADS[n.dataset.lead], built = +n.dataset.built || 1;
      n.style.fontSize = ""; n.dataset.lines = String(built); delete n.dataset.cutText;
      if (!role || !n.offsetParent || !n.textContent) continue;
      const cs = getComputedStyle(n);
      if (n.dataset.forceSize || n.dataset.forceLines) {
        if (n.dataset.forceSize) n.style.fontSize = Math.max(18, parseFloat(cs.getPropertyValue("--t-" + n.dataset.forceSize))) + "px";
        if (n.dataset.forceLines) n.dataset.lines = n.dataset.forceLines;
        if (!wholeLead(n)) n.dataset.cutText = "";
        continue;
      }
      const own = parseFloat(cs.fontSize);
      const floor = parseFloat(cs.getPropertyValue("--t-" + role.floor)) || own;
      const sizes = [own].concat(LEAD_TOKENS.map((k) => parseFloat(cs.getPropertyValue("--t-" + k)))
        .filter((v) => v < own && v >= floor).sort((a, b) => b - a));
      n.dataset.ladder = sizes.join(" ");
      let ok = wholeLead(n);
      for (let i = 1; !ok && i < sizes.length; i++) { n.style.fontSize = Math.max(18, sizes[i]) + "px"; ok = wholeLead(n); }
      for (let k = built + 1; !ok && k <= role.max(built); k++) { n.dataset.lines = String(k); ok = wholeLead(n); }
      if (!ok) n.dataset.cutText = "";
    }
  }

  function growLeads() {
    for (const n of host().querySelectorAll(".lead")) {
      if (!n.offsetParent || !n.style.fontSize || n.dataset.forceSize) continue;
      const sizes = (n.dataset.ladder || "").split(" ").map(Number), built = n.dataset.built || "1";
      let i = sizes.indexOf(parseFloat(n.style.fontSize));
      while (i > 0) {
        const was = n.dataset.lines;
        n.dataset.lines = built;
        if (i === 1) n.style.fontSize = ""; else n.style.fontSize = Math.max(18, sizes[i - 1]) + "px";
        if (wholeLead(n) && !overflows()) { i--; continue; }
        n.style.fontSize = Math.max(18, sizes[i]) + "px"; n.dataset.lines = was;
        break;
      }
      if (n.dataset.cutText !== undefined && wholeLead(n)) delete n.dataset.cutText;
    }
  }

  const heightFit = window.d1fit;
  // CB-D revision 1 (PG-15): no text in the view as large as the current objective; such text drops to the
  // largest type token below the objective's size (the tally's figures and ship name, the contract title, Health / Your ship)
  function capBelow() {
    const h = host();
    for (const n of h.querySelectorAll("[data-capped]")) { n.style.fontSize = ""; delete n.dataset.capped; }
    const obj = h.querySelector(".obj--now .obj__t");
    if (!obj || !obj.getClientRects().length) return;
    const cs = getComputedStyle(obj), s = parseFloat(cs.fontSize);
    const toks = ["4xl", "3xl", "2xl", "xl", "l", "m"].map((k) => parseFloat(cs.getPropertyValue("--t-" + k))).filter((v) => v < s);
    const below = Math.max(18, Math.max.apply(null, toks.length ? toks : [18]));
    for (const n of h.querySelectorAll(".fig__num, .fig__name, .contract__title, .ref__big")) {
      if (parseFloat(getComputedStyle(n).fontSize) >= s) { n.style.fontSize = below + "px"; n.dataset.capped = ""; }
    }
  }
  function fitAll() {
    fitText();
    capBelow();
    if (heightFit) heightFit();
    if (host().querySelector(".is-cut")) { growLeads(); capBelow(); }
  }
  // what the capture script reads (TY-R10's shape)
  window.d1leads = () => Array.from(host().querySelectorAll(".lead")).map((n) => {
    const r = n.getBoundingClientRect(), rg = document.createRange(); rg.selectNodeContents(n);
    const tr = rg.getBoundingClientRect();
    return { cls: n.className.replace(/\blead\b/, "").trim(), role: n.dataset.lead, text: n.textContent, size: parseFloat(getComputedStyle(n).fontSize),
             lines: +n.dataset.lines, cut: n.dataset.cutText !== undefined, drawn: !!n.offsetParent && !n.closest(".is-cut"),
             whole: !!n.offsetParent && wholeLead(n), boxW: Math.round(r.width), boxH: Math.round(r.height), textW: Math.round(tr.width),
             painted: Math.round(rg.getClientRects().length ? new Set(Array.from(rg.getClientRects()).map((x) => Math.round(x.top))).size : 0) };
  });
  window.d1fit = fitAll;
  window.addEventListener("load", fitAll);
  window.addEventListener("resize", fitAll);
})();
