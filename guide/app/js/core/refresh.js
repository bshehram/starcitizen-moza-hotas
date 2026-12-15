/* SC Guide, core: refresh.js (plan T854, stage S1). The start, the window's focus and the 60 s timer (R-A8).

   On window focus, and every REFRESH_MS while document.visibilityState is "visible": manifest.js,
   build-status.js and status.js are read again at the same URL (PROOF.md section 3: no query string is
   needed). A file whose hash changed is dropped and read again if shown; user.js whenever
   manifest.user.updated changed; the search index when its parts changed; then the shown section's show()
   runs again with its kept state. A status.route whose `written` is newer than the last one handled is
   navigated to once (the window tool sends a route to an open window that way). ../data/app/ptu/manifest.js
   is tried at the start and at each refresh; no file there is not a fault. Each refresh that reads a good
   manifest ends the whole window's fault and settles the per-file ones (scg.js's contract, "What cannot be
   read"): a file cleared shows again, user.js and the search index read again when theirs was one.
   SCG.refreshEvery(ms) is the tests' seam for the timer. */
(function () {
  "use strict";
  var SCG = window.SCG;
  SCG.REFRESH_MS = 60000;
  var timer = null, running = null, lastWritten = null, started = false, booted = false;

  function quiet(p) { return p.then(function (v) { return v; }, function () { return null; }); }

  function searchFiles(m) { return m && m.search && Array.isArray(m.search.files) ? m.search.files : []; }

  function searchChanged(a, b) {
    var fa = searchFiles(a), fb = searchFiles(b);
    if (fa.join("|") !== fb.join("|")) return true;
    return fb.some(function (f) { return !a.files || !b.files || a.files[f] !== b.files[f]; });
  }

  function refresh(opts) {
    opts = opts || {};
    if (running) return running;
    var ch = SCG.channel, oldM = SCG.manifest, oldUser = oldM && oldM.user ? oldM.user.updated : null;
    var dropped = [], changed = false;
    var gotStatus = quiet(SCG.loadFixed("status.js", ch));
    var gotBuild = quiet(SCG.loadFixed("build-status.js", ch));
    var gotPtu = ch === "ptu" ? Promise.resolve(true) : quiet(SCG.loadFixed("manifest.js", "ptu"));
    var gotMan = SCG.loadFixed("manifest.js", ch).then(function (m) { return {m: m}; }, function (e) { return {err: e}; });
    running = Promise.all([gotStatus, gotBuild, gotPtu, gotMan]).then(function (v) {
      SCG.status = v[0];
      SCG.buildStatus = v[1];
      SCG.channels = ["live"].concat(v[2] ? ["ptu"] : []);
      var res = v[3];
      if (res.err) {
        if (res.err.why === "unreadable") SCG.cannotReadAll("manifest.js");
        else if (!oldM) {
          if (SCG.status && SCG.status.manifest === "read" && ch === "live") SCG.cannotReadAll("manifest.js");
          else SCG.frame.setPhase("firstrun");
        }
        SCG.frame.update();
        return false;
      }
      var m = res.m, bad = SCG.checkManifest(m);
      if (bad) { SCG.manifest = m; SCG.cannotReadAll(bad); return false; }
      /* A good manifest ends the whole window's fault (scg.js's contract, kind 1): nothing needs reloading. */
      var wasFault = SCG.fault !== null;
      SCG.fault = null;
      dropped = oldM ? SCG._drop(oldM, m, ch) : [];
      changed = wasFault || !oldM || opts.channel || dropped.length > 0 || JSON.stringify(oldM) !== JSON.stringify(m);
      SCG.manifest = m;
      /* Every per-file fault is settled against this manifest first (kind 2): cleared ones show again. */
      return SCG._retryFaults(m).then(function (cleared) { return after(m, cleared); });
    }).then(function (r) { running = null; return r; }, function (e) { running = null; throw e; });
    return running;

    function after(m, cleared) {
      if (cleared.length) changed = true;
      if (changed) SCG._manifestRead(m);      /* SCG.onManifest: before the router's first handle() */
      var newUser = m.user ? m.user.updated : null;
      var userP = Promise.resolve();
      if (ch === "ptu") SCG._setUser(null);
      else if (!oldM || opts.channel || newUser !== oldUser || dropped.indexOf("user.js") >= 0 || cleared.indexOf("user.js") >= 0) {
        changed = true;
        if (m.user && m.files && Object.prototype.hasOwnProperty.call(m.files, "user.js")) {
          userP = SCG.load("user.js", "You").then(function (u) { SCG._setUser(u); }, function () { /* the loader set the fault */ });
        } else if (!m.user && (!SCG.buildStatus || SCG.buildStatus.ok !== false)) {
          SCG._setUser(null);
        }
      }
      var searchP = Promise.resolve();
      var searchCleared = cleared.some(function (f) { return searchFiles(m).indexOf(f) >= 0; });
      if ((oldM && !opts.channel && searchChanged(oldM, m)) || searchCleared) searchP = SCG.search.load();
      if (opts.channel && SCG.search.loaded()) searchP = SCG.search.load();
      return Promise.all([userP, searchP]).then(function () {
        SCG.frame.setPhase("ready");
        /* The status read with the first manifest is the one the window was opened with (begin() takes its
           route when the address has none); with no status then, "" marks nothing handled, so the first status
           written later is taken (T890: until then a window opened with no status.js ignored the first). */
        var st = SCG.status, w = st && typeof st.written === "string" ? st.written : null;
        if (lastWritten === null) lastWritten = w || "";
        else if (w && w > lastWritten) {
          lastWritten = w;
          if (typeof st.route === "string" && /^#\//.test(st.route)) { SCG.go(st.route); return true; }
        }
        if (started && changed) SCG.reshow();
        else if (!started && booted) begin();
        return changed;
      });
    }
  }

  function tick() { if (document.visibilityState === "visible") refresh(); }

  SCG.refresh = refresh;
  SCG.refreshEvery = function (ms) {
    SCG.REFRESH_MS = ms;
    if (timer) clearInterval(timer);
    timer = setInterval(tick, ms);
  };

  /* The start: the frame, then the data, then the route; the search index after the first paint. */
  SCG.start = function () {
    SCG.frame.build();
    SCG.search.wire();
    booted = true;
    refresh().then(begin);
    SCG.refreshEvery(SCG.REFRESH_MS);
    window.addEventListener("focus", function () { refresh(); });
  };

  function begin() {
    if (started || !SCG.manifest || SCG.fault) return;
    if (!location.hash || location.hash === "#" || location.hash === "#/") {
        var st = SCG.status, last = SCG.store.get("route", null);
        var to = st && typeof st.route === "string" && /^#\//.test(st.route) ? st.route
               : typeof last === "string" && /^#\//.test(last) ? last : null;
        if (to) location.replace(to);
      }
      started = true;
      SCG.router.start();
      var later = function () { setTimeout(function () { SCG.search.load(); }, 0); };
      if (window.requestAnimationFrame) window.requestAnimationFrame(later); else later();
  }
})();
