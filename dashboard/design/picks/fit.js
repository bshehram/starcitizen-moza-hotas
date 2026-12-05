// The mockup's fit (not the page's code): mirrors app.js fit()'s order, the highest data-cut first and
// later blocks before earlier ones at one level, until the view region no longer overflows. Cards the
// fit drops are named on the "Also:" line. The result is left on <html data-fit-cut> for the capture.
(function () {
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
    for (const m of host.querySelectorAll("[data-more]")) {
      const n = m.closest("section, .blk").querySelectorAll("[data-row].is-cut").length;
      m.hidden = n === 0; m.textContent = n ? "and " + n + " more" : "";
    }
  }
  function fit() {
    const v = document.getElementById("view"), host = document.getElementById("view-host");
    if (!v || !host) return;
    const cuts = Array.from(host.querySelectorAll("[data-cut]"));
    cuts.forEach((n) => n.classList.remove("is-cut"));
    const at = new Map(cuts.map((n, i) => [n, i]));
    const order = cuts.slice().sort((a, b) => (+b.dataset.cut - +a.dataset.cut) || (at.get(b) - at.get(a)));
    const also = host.querySelector("[data-also]");
    const base = also ? JSON.parse(also.dataset.also || "[]") : [];
    const setAlso = () => {
      if (!also) return;
      const names = base.concat(Array.from(host.querySelectorAll(".ore.is-cut[data-name]")).map((n) => n.dataset.name));
      also.hidden = names.length === 0;
      also.textContent = names.length ? "Also: " + names.join(", ") : "";
    };
    setAlso();
    fitFigures(host);
    counts(host);
    const over = () => v.scrollHeight > v.clientHeight + 1;
    const done = [];
    for (const n of order) {
      if (!over()) break;
      if (n.classList.contains("is-cut")) continue;
      // a card part goes from every card at once (data-group): no card keeps a line its neighbour lost
      const grp = n.dataset.group ? Array.from(host.querySelectorAll('[data-group="' + n.dataset.group + '"]')) : [n];
      grp.forEach((g) => g.classList.add("is-cut"));
      done.push(n.dataset.group || n.dataset.key || n.className.replace(" is-cut", ""));
      setAlso();
      counts(host);
      fitFigures(host);
    }
    document.documentElement.dataset.fitCut = done.join(" | ");
    document.documentElement.dataset.fitOver = over() ? "1" : "0";
  }
  window.d1fit = fit;
  window.addEventListener("load", fit);
  window.addEventListener("resize", fit);
})();
