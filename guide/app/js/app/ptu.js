/* SC Guide: js/app/ptu.js (plan T854, stage S4; T894). What the PTU channel shows beyond the frame's part.

   While SCG.channel is "ptu" the band "ptu" is set (SCG.band.set, grade GRADES.ptu, the stylesheet's band--ptu
   draws the hatching and the diamond sign): "PTU build <version>: provisional, not the live game" and a "Back
   to Live" button, which calls SCG.setChannel("live") and so keeps the route. In live the band is cleared.
   The rest of R-T3 is the frame's: every pane made by SCG.pane carries the PTU line, SCG.user() and
   SCG.overlay() answer null, the search index holds no store row.

   The band follows the channel through SCG.onManifest: SCG.setChannel switches by reading the other channel's
   manifest, and each manifest read runs sync(). The version shows "?" while the manifest shown is not a PTU
   one. */
(function () {
  "use strict";
  var SCG = window.SCG;

  function version() {
    var m = SCG.manifest;
    return m && m.channel === "ptu" && m.build && m.build.version != null ? String(m.build.version) : null;
  }

  function sync() {
    if (!SCG.band || !SCG.dom) return;
    if (SCG.channel !== "ptu") { SCG.band.clear("ptu"); return; }
    var D = SCG.dom, v = version();
    var back = D.el("button", {"class": "fl", type: "button", "data-act": "live"}, "Back to Live");
    back.addEventListener("click", function () { SCG.setChannel("live"); });
    SCG.band.set("ptu", {grade: SCG.band.GRADES.ptu, kind: "ptu", key: "PTU",
                         nodes: [D.el("span", "band__w", "PTU build " + (v == null ? "?" : v) + ": provisional, not the live game"),
                                 " ", back]});
  }

  /* SCG.onManifest (S1) runs at the start and at each manifest that differs: a channel switch reads the other
     channel's manifest, so the band follows the channel, with the version of the manifest shown. */
  if (typeof SCG.onManifest === "function") SCG.onManifest(function () { sync(); });

  SCG.ptuBand = {sync: sync};
})();
