// The mockup's text fit (not the page's code). It mirrors plan T390 §5 "The mechanism": fitText() and
// wholeLead() as written there, run before the height fit (fit.js, the picks stand-in of app.js fit()),
// and growLeads() after it when the height fit dropped something. Mockup-only extra: a lead with
// data-force-size / data-force-lines is drawn at that token and on those lines, to show a choice the
// rule does not make (the brief's "both ways" pairs).
// In line with app.js on main since Dec 11 (T434, main at 3215690, after stages W2 and W3): the scale
// has no 5xl (TY-R12 took --t-5xl out of the stylesheet and the script) and ends at "l" and "m" for
// W3's `cell` role (TY-R15), and growLeads() takes the cut mark off any drawn lead that is now whole,
// as app.js does. The captures in captures/ were drawn before that, with W1's version (5xl first, no
// cell role, the mark taken off only a lead under its own size). No tracker lead starts above --t-4xl
// or is a cell, and "l" and "m" sit under the other two floors, so this version draws the same sizes
// [inferred from tracker.css and built.css; not drawn again]. app.js's wholeLead() also divides both
// widths by the drawn scale, which changes no comparison; the stand-in leaves that out.
(function () {
  "use strict";
  const LEADS = Object.freeze({
    name:     { floor: "2xl", max: (built) => Math.max(built, 2) },
    sentence: { floor: "xl",  max: (built) => built + 1 },
    cell:     { floor: "m",   max: (built) => built + 1 },
  });
  const LEAD_TOKENS = ["4xl", "3xl", "2xl", "xl", "l", "m"];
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
      if (!n.offsetParent || n.dataset.forceSize || n.dataset.forceLines) continue;
      if (n.style.fontSize) {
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
      }
      if (n.dataset.cutText !== undefined && wholeLead(n)) delete n.dataset.cutText;
    }
  }

  const heightFit = window.d1fit;
  function fitAll() {
    fitText();
    if (heightFit) heightFit();
    if (host().querySelector(".is-cut")) growLeads();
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
