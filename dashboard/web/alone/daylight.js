  // ---- Daylight on a page of its own (tools/pages.py): the section, the planet in the address, the clock
  const inAddress = () => { const k = location.hash.slice(1).toLowerCase(); return DATA.catalog.bodies.some((b) => b.key === k) ? k : null; };
  const first = inAddress(), live = [], block = vDaylight({ start: first ? { body: first, why: "link" } : {}, clocks: DATA.clocks, rows: [] })[0];
  const tick = () => { for (const f of live) guarded("tick", () => f(nowMs())); };
  document.getElementById("view-host").appendChild(block.build(block.data, live));
  // a planet picked goes into the address, to be kept or sent; an address changed by hand is followed, one of no planet to Nyx I
  ds.ui.pick.addEventListener("click", () => guarded("address", () => { if (ds.picked && ds.picked !== inAddress()) history.replaceState(null, "", "#" + ds.picked); }));
  window.addEventListener("hashchange", () => guarded("address", () => { const k = inAddress() || DS_HOME; if (ds.q || k !== dsBody().key) dsPick(k); }));
  tick();
  setInterval(tick, 1000);
