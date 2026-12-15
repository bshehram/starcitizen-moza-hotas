/* SC Guide, You: yours.js (plan T854, stage S3; T893). The `yours` block a Knowledge record shows (PLAN 4.6,
   "Yours on every record"): SCG.block("yours", fn); fn(address) is null when SCG.overlay(address) is null,
   else a .blk.yours section with one line per overlay key, in this order: home, owned (how many, where, since),
   fitted on, refining, here, standing, planned, written about (folded past 8), noted (the first note and the
   count), turned down, awarded, the dashboard's plan. A key this file does not know is shown as its word and a
   count (data-key="other"). Every line carries data-key, so a test can find it. */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var FOLD = 8;
  var KNOWN = ["home", "owned", "fitted", "refining", "here", "standing", "planned", "written", "noted", "rejected",
               "awarded", "dashboard"];

  function Y() { return SCG.you; }
  function list(v) { return Array.isArray(v) ? v : []; }
  function joinNodes(nodes, sep) {
    var out = [];
    nodes.forEach(function (n, i) { if (i) out.push(sep); out.push(n); });
    return out;
  }
  function li(key) {
    var a = [];
    for (var i = 1; i < arguments.length; i++) a.push(arguments[i]);
    return el("li", {"data-key": key}, a);
  }
  /* A pair, or for "here" an order {order, label}. */
  function pairOr(x) {
    if (Array.isArray(x)) return Y().pair(x);
    if (x && typeof x === "object" && x.order != null) return el("span", null, "refinery order “", String(x.label == null ? x.order : x.label), "”");
    return D.unknown();
  }
  function at(x) { return x && x.at && x.at.length ? [" at ", Y().pair(x.at)] : x && "at" in x ? [" at ", D.unknown()] : null; }

  function owned(o) {
    if (o.what === "ship") return ["your ship", at(o)];
    if (o.what === "item") return [o.n == null ? D.unknown() : String(o.n), " held", at(o)];
    if (o.what === "lot") return ["a lot, q", o.q == null ? D.unknown() : String(o.q), ", ",
                                  o.scu === "not read" || o.scu == null ? D.unknown() : String(o.scu), " SCU", at(o)];
    if (o.what === "blueprint") return ["the blueprint", o.received ? [", since ", D.day(o.received)] : null];
    return [String(o.what == null ? "?" : o.what), at(o)];
  }

  /* Links folded past FOLD, with "Show all N". */
  function folded(pairs) {
    var box = el("span", "yl");
    function draw(all) {
      D.clear(box);
      var shown = all ? pairs : pairs.slice(0, FOLD);
      box.appendChild(el("span", null, joinNodes(shown.map(pairOr), ", ")));
      if (!all && pairs.length > FOLD) {
        var b = el("button", {"class": "more", type: "button"}, "Show all " + pairs.length);
        b.addEventListener("click", function () { draw(true); });
        box.appendChild(D.text(" "));
        box.appendChild(b);
      }
    }
    draw(false);
    return box;
  }

  function lines(ov) {
    var out = [];
    if (ov.home) out.push(li("home", "Your home port."));
    var own = list(ov.owned);
    if (own.length) out.push(li("owned", "Owned: ", own.length + (own.length === 1 ? " entry" : " entries"), ": ",
                                joinNodes(own.map(function (o) { return el("span", null, owned(o || {})); }), "; ")));
    list(ov.fitted).forEach(function (f) {
      out.push(li("fitted", "Fitted on ", pairOr(f && f.on), f && f.crafted ? [" ", D.chip("Crafted")] : null));
    });
    list(ov.refining).forEach(function (r) {
      r = r || {};
      out.push(li("refining", "Refining: q", r.q == null ? D.unknown() : String(r.q), ", ",
                  r.scu == null ? D.unknown() : String(r.scu), " SCU", at(r), ", ready ", Y().clock(r.ready_at)));
    });
    if (list(ov.here).length) out.push(li("here", "Yours here: ", folded(list(ov.here))));
    if (ov.standing && typeof ov.standing === "object") {
      var s = ov.standing;
      out.push(li("standing", "Your standing: ", D.num(s.value), s.goal_rank ? [", goal ", String(s.goal_rank)] : null,
                  s.ladder ? [" on ", pairOr(s.ladder)] : null));
    }
    if (list(ov.planned).length) out.push(li("planned", "Planned in: ", folded(list(ov.planned))));
    var w = list(ov.written);
    if (w.length) out.push(li("written", "Written about in ", String(w.length), w.length === 1 ? " entry: " : " entries: ", folded(w)));
    var n = list(ov.noted);
    if (n.length) out.push(li("noted", "Noted: ", pairOr(n[0]), n.length > 1 ? " (" + n.length + " notes)" : " (1 note)"));
    if (ov.rejected) out.push(li("rejected", "You turned it down."));
    if (list(ov.awarded).length) out.push(li("awarded", "Awarded: ", folded(list(ov.awarded))));
    if (ov.dashboard) out.push(li("dashboard", "Named in the dashboard's mining plan."));
    Object.keys(ov).forEach(function (k) {
      if (KNOWN.indexOf(k) >= 0) return;
      var v = ov[k], c = Array.isArray(v) ? v.length : 1;
      out.push(li("other", k, ": ", String(c)));
    });
    return out;
  }

  SCG.block("yours", function (address) {
    var ov = SCG.overlay(address);
    if (ov == null || typeof ov !== "object") return null;
    return el("section", {"class": "blk yours", "data-yours": String(address)},
              el("h3", "cap", "Yours"), el("ul", null, lines(ov)));
  });
})();
