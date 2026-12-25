  /* What every page's script may use, before the parts cut out of app.js and the section's own (tools/pages.py puts all of it
     in one function, so the kit's h, icon and guarded hold in here too once the script runs on). Nothing is asked for: what a
     page shows is in the page. */
  const DATA = JSON.parse(document.getElementById("data").textContent);
  let TIME = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" });         // the visitor's own form
  const nowMs = () => Date.now();
  const alone = (() => {
    const HANDS = 20000, doc = document.documentElement, turned = [], beats = [], heard = [];

    // ---- the other pages: on the web and on the service a folder answers, on a disk its file must be named
    const more = document.getElementById("more-pages"), built = more.dataset.pages.split(" "), disk = location.protocol === "file:" ? "index.html" : "";
    more.href = "../" + disk;
    const other = (name, tail) => (built.includes(name) ? "../" + name + "/" + disk + (tail || "") : null);

    // ---- the layout: alone.css's own three
    const phone = window.matchMedia("(max-width: 53.74em), (max-height: 31em)");
    const wide = window.matchMedia("(min-width: 80em) and (min-height: 31.01em) and (min-aspect-ratio: 6/5)");
    const layout = () => (phone.matches ? "phone" : wide.matches ? "landscape" : "portrait");
    let was = layout();
    const turn = () => { const now = layout(); if (now === was) return; was = now; for (const f of turned) guarded("layout", f); };
    phone.addEventListener("change", turn);
    wide.addEventListener("change", turn);

    // ---- hands: a pointer that only lies there says nothing, though the browser may send its place again when the page moves under it
    let hand = -Infinity, px = null, py = null;
    const touched = () => { hand = Date.now(); };
    for (const what of ["pointerdown", "wheel", "keydown", "touchmove"]) window.addEventListener(what, touched, { passive: true, capture: true });
    window.addEventListener("pointermove", (e) => {
      if (px !== null && (e.screenX !== px || e.screenY !== py)) touched();
      px = e.screenX;
      py = e.screenY;
    }, { passive: true, capture: true });
    const hands = () => Math.abs(Date.now() - hand) < HANDS;             // a clock set back does not hold it for good

    // ---- the page scrolls, not a box in it
    const stick = () => parseFloat(getComputedStyle(doc).scrollPaddingTop) || 0;
    const top = (node, under = 0) => window.scrollTo(0, Math.max(0, node.getBoundingClientRect().top + window.scrollY - stick() - under));

    // ---- the bar: what is picked and the search. The panel stands open but on a phone, where the button opens it
    let bars = 0;
    function bar({ pick, find, query }) {
      const name = h("span", "bar__atn", ""), at = h("button", "bar__at", name, icon("down")), input = h("input", ""), x = h("button", "bar__x", icon("x"));
      const panel = h("div", "bar__panel"), node = h("section", "bar frame", at, h("label", "bar__find find__box", icon("find"), input, x), panel);
      let last = "", from = 0;
      const open = () => node.classList.contains("is-open");
      const say = () => { at.setAttribute("aria-expanded", String(open())); at.setAttribute("aria-label", pick + (name.textContent ? ", " + name.textContent : "")); };
      const shut = () => { node.classList.remove("is-open"); say(); };
      const back = () => { shut(); window.scrollTo(0, from); };          // to where the page stood when it was opened
      const typed = () => { x.hidden = !input.value; const q = input.value.trim(); if (q === last) return; last = q; if (open()) shut(); query(q); };
      const empty = () => { input.value = ""; typed(); input.focus(); };
      at.type = x.type = "button";
      panel.id = "bar-panel" + (bars++ || "");
      at.setAttribute("aria-controls", panel.id);
      at.addEventListener("click", () => {
        if (open()) { back(); return; }
        from = window.scrollY;
        node.classList.add("is-open");                                   // in the page's flow while it is open: the bar stands where it stood
        say();
        const y = node.getBoundingClientRect().top + window.scrollY;
        if (from > y) window.scrollTo(0, y);
      });
      x.hidden = true;
      x.setAttribute("aria-label", "Empty the search");
      x.addEventListener("click", () => guarded("search", empty));
      input.type = "text";
      input.placeholder = find;
      input.setAttribute("aria-label", find);
      input.maxLength = 60;
      input.autocomplete = "off";
      input.spellcheck = false;
      input.setAttribute("enterkeyhint", "search");
      input.addEventListener("input", () => guarded("search", typed));
      input.addEventListener("keydown", (e) => {
        if (e.key === "Escape" && input.value) { e.stopPropagation(); guarded("search", empty); }
        if (e.key === "Enter" && phone.matches) input.blur();            // a phone's keyboard goes, and the list is seen
      });
      window.addEventListener("keydown", (e) => { if (e.key === "Escape" && open()) { back(); at.focus({ preventScroll: true }); } });
      turned.push(shut);
      say();
      return {
        node: node, panel: panel, shut: shut,
        at: (words, off) => { setText(name, words === null || words === undefined ? "" : String(words)); at.classList.toggle("is-off", !!off); say(); },
        text: (s) => { input.value = s; last = input.value.trim(); x.hidden = !input.value; },
      };
    }

    // ---- the copy button: the words of `node`, said at the button for 2 s
    function copy(node) {
      const say = h("span", "copy__s"), n = h("button", "copy", icon("copy"), say);
      let t = 0;
      n.type = "button";
      n.title = "Copy the name";
      n.setAttribute("aria-label", "Copy the name " + node.textContent);
      say.setAttribute("role", "status");
      const put = (cls, words) => {
        n.classList.remove("is-done", "is-not");
        if (cls) n.classList.add(cls);
        n.querySelector("use").setAttribute("href", cls === "is-done" ? "#i-check" : "#i-copy");
        say.textContent = words;
        clearTimeout(t);
        if (cls) t = setTimeout(() => put("", ""), 2000);
      };
      n.addEventListener("click", async (e) => {
        e.stopPropagation();
        try {
          await navigator.clipboard.writeText(node.textContent);
          put("is-done", "Copied");
        } catch (err) {                                                  // none here, or refused: the name is selected, to be copied by hand
          const s = window.getSelection(), r = document.createRange();
          r.selectNodeContents(node);
          s.removeAllRanges();
          s.addRange(r);
          put("is-not", window.matchMedia("(pointer: coarse)").matches ? "Hold to copy" : "Press Ctrl+C");
        }
      });
      return n;
    }

    // ---- the clock: each beat reads it anew, and one comes at once when the page is seen again after a sleep
    let zone = TIME.resolvedOptions().timeZone;
    function beat() {
      const now = Intl.DateTimeFormat().resolvedOptions().timeZone, ms = nowMs();
      if (now !== zone) { zone = now; TIME = new Intl.DateTimeFormat(undefined, { hour: "numeric", minute: "2-digit" }); }
      for (const f of beats) guarded("tick", () => f(ms));
    }
    function tick(fn) {
      if (!beats.length) {
        setInterval(beat, 1000);
        document.addEventListener("visibilitychange", () => { if (document.visibilityState === "visible") beat(); });
        document.addEventListener("resume", beat);
        window.addEventListener("pageshow", beat);
        window.addEventListener("focus", beat);
      }
      beats.push(fn);
      guarded("tick", () => fn(nowMs()));
    }

    // ---- the last address: an installed page starts with none, and comes back to where it was. Storage refused: it starts anew
    const KEPT = "sc-alone:" + more.dataset.page;
    const keep = () => { try { if (location.hash) localStorage.setItem(KEPT, location.hash); else localStorage.removeItem(KEPT); } catch (err) { /* refused, or full */ } };
    if (!location.hash && window.matchMedia("(display-mode: standalone)").matches) {
      try { const old = localStorage.getItem(KEPT); if (old && old.startsWith("#")) history.replaceState(history.state, "", old); } catch (err) { /* refused */ }
    }

    // ---- the address: #first&key=value, all in small letters. The browser's history holds how far the page is scrolled beside it
    const plain = (s) => { try { return decodeURIComponent(s).toLowerCase(); } catch (err) { return s.toLowerCase(); } };
    const parts = () => location.hash.slice(1).split("&").filter(Boolean).map((p) => { const i = p.indexOf("="); return i < 0 ? [null, plain(p)] : [plain(p.slice(0, i)), plain(p.slice(i + 1))]; });
    const place = () => ({ y: Math.round(window.scrollY) });
    let resting = 0;
    const rest = () => { clearTimeout(resting); resting = 0; guarded("address", () => history.replaceState(place(), "")); };
    const address = {
      get first() { const p = parts()[0]; return p && p[0] === null ? p[1] : null; },
      get: (key) => { const p = parts().find((x) => x[0] === key); return p ? p[1] : null; },
      set: (first, rest) => {
        const out = first === null || first === undefined ? [] : [encodeURIComponent(first)];
        for (const [k, v] of Object.entries(rest || {})) if (v !== null && v !== undefined) out.push(encodeURIComponent(k) + "=" + encodeURIComponent(v));
        const to = out.length ? "#" + out.join("&") : "";
        if (to === location.hash) return;
        history.replaceState(place(), "", to || location.pathname + location.search);
        keep();
      },
      on: (fn) => { heard.push(fn); },
    };
    window.addEventListener("hashchange", () => { keep(); for (const f of heard) guarded("address", f); });
    window.addEventListener("scroll", () => { if (!resting) resting = setTimeout(rest, 400); }, { passive: true });
    const y = history.state && history.state.y;
    history.scrollRestoration = "manual";
    if (num(y) && y > 0) document.addEventListener("DOMContentLoaded", () => window.scrollTo(0, y));      // the section stands by then: this script ends before it

    // ---- on the web alone: the home screen, a copy for when there is no network, and the new version in a tab left open
    function web() {
      const HOUR = 3600000, REST = 60000, opened = Date.now(), link = (rel, href) => { const n = document.createElement("link"); n.rel = rel; n.href = href; document.head.append(n); };
      link("manifest", "manifest.webmanifest");
      link("apple-touch-icon", "../icon-192.png");
      const sw = navigator.serviceWorker;
      if (!sw) return;
      let reg = null, asked = opened, had = !!sw.controller, due = false;
      const look = () => {                                               // the browser asks for the worker's file; this page asks for nothing
        const now = Date.now();
        if (due && (document.visibilityState === "hidden" || Math.abs(now - Math.max(hand, opened)) >= REST)) { due = false; location.reload(); return; }
        if (reg && Math.abs(now - asked) >= HOUR) { asked = now; reg.update().catch(() => 0); }      // no network: asked again in an hour
      };
      sw.addEventListener("controllerchange", () => { due = had; had = true; look(); });      // the first worker of a first visit brings nothing new
      sw.register("../sw.js").then((r) => { reg = r; }, () => 0);          // refused, as in a private window: the page is whole without it
      setInterval(look, 5000);                                           // and so at a return after a sleep
    }
    if (location.protocol === "https:") web();                           // never from disk, nor from the dashboard's service

    return { root: document.getElementById("view-host"), page: other, layout: layout, onLayout: (fn) => { turned.push(fn); }, bar: bar, top: top, hands: hands, copy: copy, tick: tick, address: address };
  })();
