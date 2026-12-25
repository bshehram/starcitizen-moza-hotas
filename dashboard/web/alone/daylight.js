  /* ---- Daylight on a page of its own (tools/pages.py): what the dashboard gives this section, given here with no service; what
     this page does its own way (`dsAlone`, which the section's code asks); the address; the clock. Names of its own: dsa... */
  const dayNow = null, dayAsk = () => null;                 // the user's own place, and the buttons that tell the service of it
  function catFetch(S, path, model, notWords, draw) {       // app.js's own, but the answer is here already
    S.cseq += 1;
    S.cat = model(DATA.catalog);
    S.cstate = S.cat ? "held" : "failed";
    S.cerr = S.cat ? "" : notWords;
    draw();
  }

  // ---- the picker's button, on a phone alone: the body's name; it opens the bodies under the bar, in the page's own flow
  const dsaName = h("span", "dsp__atn"), dsaAt = h("button", "dsp__at", dsaName, icon("down"));
  let dsaWas = 0;                                           // how far down the page was when the bodies were opened
  dsaAt.type = "button";
  dsaAt.setAttribute("aria-expanded", "false");
  const dsaIsOpen = () => ds.ui.pick.classList.contains("is-open");
  function dsaShut() {
    ds.ui.pick.classList.remove("is-open");
    dsaAt.setAttribute("aria-expanded", "false");
  }
  function dsaBack() {                                      // shut with nothing picked: back to where the page was
    dsaShut();
    window.scrollTo(0, dsaWas);
  }
  dsaAt.addEventListener("click", () => {
    if (dsaIsOpen()) { dsaBack(); return; }
    dsaWas = window.scrollY;
    ds.ui.pick.classList.add("is-open");
    dsaAt.setAttribute("aria-expanded", "true");
    const top = ds.ui.pick.getBoundingClientRect().top + window.scrollY;
    if (dsaWas > top) window.scrollTo(0, top);              // the bar stands where it stood; the page moves under it
  });

  // ---- the address: #hurston&local=22, or #nyx-i&show=halls&ground=desert&open=planters-claim. Not the search
  const DSA_SHOW = new Map([["halls", DS_HALLS], ["hostile", "Hostile sites"], ["all", "All"]]);       // none: the regions
  const dsaWord = (s) => s.toLowerCase().replace(/ /g, "-");
  const dsaRegions = (b, chip) => chip === DS_REGIONS && b.places.some((e) => e.k === "region");
  function dsaRead() {                                      // what the page shows by it; a part not known is passed over
    const b = ds.cat.by.get(alone.address.first) || ds.cat.by.get(DS_HOME), part = alone.address.get, nyx = dsaRegions(b, DS_REGIONS);
    const chip = (nyx && DSA_SHOW.get(part("show"))) || DS_REGIONS, regions = nyx && chip === DS_REGIONS, region = regions ? b.by.get(part("open")) : null;
    return { body: b.key, chip: chip, ground: (!regions && [DS_NO_TREES].concat(b.places.map((e) => e.g)).find((g) => g && dsaWord(g) === part("ground"))) || null,
             open: region && region.k === "region" ? b.key + "/" + region.p : null, more: null, q: "", hour: /^([01]?\d|2[0-3])$/.test(part("local") || "") ? Number(part("local")) : null, hours: false };
  }
  function dsaWrite() {                                     // every choice but the search; opening the page writes nothing
    const b = dsBody(), show = dsaRegions(b, DS_REGIONS) ? Array.from(DSA_SHOW.keys()).find((k) => DSA_SHOW.get(k) === ds.chip) : null;
    alone.address.set(b.key, { show: show || null, ground: ds.ground && !dsaRegions(b, ds.chip) ? dsaWord(ds.ground) : null, local: ds.hour === null ? null : two(ds.hour), open: ds.open ? ds.open.slice(b.key.length + 1) : null });
  }

  // ---- where the page stands after a choice. `under`: what of the list itself stays at the top, beside the bar
  const dsaAbove = (n, under = 0) => n.getBoundingClientRect().top < (parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0) + under;
  function dsaTop() {                                       // the body from its head; not downward to it, over bodies still in sight
    if (dsaAbove(ds.ui.main)) alone.top(ds.ui.main);
  }
  const dsaTouch = window.matchMedia("(hover: none)");
  const dsaRow = (id) => Array.from(ds.ui.list.querySelectorAll(".ds__row--region")).find((r) => r.dataset.id === id);
  const dsAlone = {
    at: dsaAt,
    // the order waits for a hand on the list, 20 s long and not for good: a mouse may be left lying on it. A finger is on the
    // list or on nothing, and what a phone says of `:hover` tells of its last tap
    held: (list) => alone.hands() && (dsaTouch.matches || list.matches(":hover") || !!list.querySelector(":focus-visible")),
    wide: () => alone.layout() === "landscape",             // the script turns where the style does
    label: () => 4 * (parseFloat(getComputedStyle(ds.ui.axis.node).fontSize) || 18),       // an hour's least room: four of its letters' height
    // an hour over the bars, without its half of the day in whatever words the visitor has for it
    hour: (t) => TIME.formatToParts(new Date(t)).filter((p) => p.type !== "dayPeriod").map((p) => p.value).join("").trim(),
    // a name breaks between its words and never inside "SPAL-21": it is read off here and typed elsewhere. The text is the same
    words: (s) => s.split(/( )/).map((w) => (/-/.test(w) && w.length < 20 ? h("span", "day__nw", w) : w)),
    copy: (name, id) => {
      const b = alone.copy(name);
      b.classList.add("ds__copy");
      b.dataset.k = "copy/" + id;                           // the keyboard finds it again when the list is put in a new order
      return b;
    },
    shown: (body) => {                                      // on the picker's button; quiet while a search shows other bodies' places
      setText(dsaName, body.name);
      dsaAt.setAttribute("aria-label", body.name + ", pick a planet or a moon");
      dsaAt.classList.toggle("is-off", !!ds.q);
    },
    chose: () => {                                          // a body, a filter, a letter of the search: the list from its start
      dsaShut();
      dsaTop();
      if (!ds.q) dsaWrite();
    },
    turned: (id) => {                                       // a region opened: its line goes up under the hours and its group's head. Closed: where it is in sight
      const n = dsaRow(id), u = ds.ui, stuck = (x) => (getComputedStyle(x).position === "sticky" ? x.offsetHeight : 0);
      const at = n && (n.closest(".ds__grp") || n), under = stuck(u.ax) + stuck(u.list.querySelector(".ds__hh"));
      if (n && (ds.open === id || dsaAbove(at, under))) alone.top(at, under);
      dsaWrite();
    },
    close: (x) => {                                         // at the end of an opened region: on a phone its line is far above
      const b = dayButton("pbtn--quiet ds__more ds__close", "x", "Close " + x.name, () => {
        const keys = b.matches(":focus-visible");
        dsaRow(x.id).click();
        if (keys) dsaRow(x.id).querySelector(".ds__open").focus({ preventScroll: true });
      });
      b.dataset.k = "close/" + x.id;
      return b;
    },
  };

  const dsaBlock = vDaylight({ start: {}, clocks: DATA.clocks, rows: [] })[0], dsaLive = [];
  alone.root.appendChild(dsaBlock.build(dsaBlock.data, dsaLive));
  Object.assign(ds, dsaRead());
  ds.ui.pick.addEventListener("click", (e) => { if (e.target.closest(".dsp__b")) { dsaShut(); dsaTop(); } });      // also of the body that is shown
  ds.ui.pick.addEventListener("keydown", (e) => { if (e.key === "Escape" && dsaIsOpen()) { dsaBack(); dsaAt.focus({ preventScroll: true }); } });
  alone.onLayout(() => { dsaShut(); dsTick(nowMs()); });
  alone.address.on(() => {                                  // changed by hand, or a kept one put back
    ds.ui.find.value = "";
    Object.assign(ds, dsaRead());
    dsTick(nowMs());
    dsaTop();
  });
  alone.tick((now) => dsaLive.forEach((f) => f(now)));
