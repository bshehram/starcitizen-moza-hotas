/* SC Guide, core: scg.js (plan T854, stage S1). The SCG namespace, SCG.put, the loader, the channel.

   THE CONTRACT the other stages (S2 Knowledge, S3 You, S4 Changes, About, the PTU switch) build on:

   - SCG.put(name, value): takes the value for the script that is running (document.currentScript); the file
     x.y.js must put the name x.y. A put with no load waiting, or under another name, is dropped and the file
     counts as unreadable.
   - SCG.load(file) -> Promise<value>: file is one of the three fixed files ("status.js", "build-status.js",
     "manifest.js") or a key of the current manifest's files that matches ^[a-z0-9_]+(\.[a-z0-9_-]+)*\.js$;
     anything else rejects without a request. One request per file per manifest hash; a value is kept until its
     hash changes. A load that fails for a file the manifest names puts the app in "cannot read the data files".
   - SCG.channels: the channels whose manifest loaded (../data/app/ptu/manifest.js is tried at the start and at
     each refresh; no file there is not a fault). In ptu the build line carries the chip "PTU" and <html> has
     data-channel="ptu"; the band's words and the switch itself are S4's.
   - SCG.manifest, SCG.status, SCG.buildStatus, SCG.channel ("live" or "ptu"), SCG.setChannel(c),
     SCG.user() (the value of user.js, or null: no store, a store fault's last good is still the value, and
     always null in ptu), SCG.overlay(address) (the overlay entry or null; null in ptu).
   - SCG.section(route, {mount(el), show(state, route), hide(), state()}): a section's module. The router calls
     show with the state it kept; the module never reads location.
   - SCG.go(route), SCG.href(address) -> "#/go/kind:id", SCG.route (parsed: section, record address, query).
   - SCG.nameOf(address) -> name or null from the search index (the store's refs and about are bare
     addresses), and SCG.whenNames(fn), called once the index is loaded, so a view can draw names it lacked.
   - SCG.dom: el(tag, cls, ...children), text(s), tokens(cellOrText) -> DocumentFragment (strings, b, m, l,
     band, and null as "?"), mark(known or [kind, detail]), link(address, name), chip(word), unknown(),
     day(iso), num(n), img(name, alt).
   - SCG.pane({cap, aside, flush}) -> {el, body}: the only way a pane is made (it adds the PTU line in ptu).
   - SCG.list({rowHeight, columns, rows, renderRow, onOpen}) -> {el, setRows, scrollTo, state}.
   - SCG.band.set(id, {grade, kind, nodes}) / clear(id): the gravest shows; SCG.block(name, fn) /
     SCG.blockFor(name): a registry S2's record page and S3's yours meet in.
   - SCG.onManifest(fn): fn(manifest) runs once SCG.manifest is set, before the router's first handle() (so a
     stage can register its sections from manifest.sections), and again at each later manifest that differs
     (a refresh, a channel switch); registered after a manifest was read, it runs at once. A fault inside fn
     stays its own: the other fns still run.

   Also here: SCG.FOCUS_SEARCH_ON_RETURN (the user's answer of Dec 15, 2026: the search box takes the focus
   when the window comes back to the front), SCG.fault (the file the app cannot read, or null). */
(function () {
  "use strict";
  var SCG = window.SCG = {
    FOCUS_SEARCH_ON_RETURN: true,
    channel: "live",
    channels: [],
    manifest: null,
    status: null,
    buildStatus: null,
    fault: null,
    route: null
  };
  var DATA_FILE = /^[a-z0-9_]+(\.[a-z0-9_-]+)*\.js$/;
  var waiting = [];            // [{script, name, got, value, bad}]
  var cache = {};              // channel + "/" + file -> {hash, promise}
  var userValue = null;
  var blocks = {};
  var onM = [];

  function nameOfFile(file) { return file.replace(/\.js$/, ""); }

  SCG.put = function (name, value) {
    var s = document.currentScript, w = null;
    for (var i = 0; i < waiting.length; i++) if (waiting[i].script === s) w = waiting[i];
    if (!w) return;                                  // no load waiting: dropped
    if (w.got || w.name !== name) { w.bad = true; return; }
    w.got = true;
    w.value = value;
  };

  /* One request for one script path; resolves with the put value, rejects with {file, why}. */
  function request(path, name, file) {
    return new Promise(function (resolve, reject) {
      var s;
      try { s = SCG.dom.script(path, name); } catch (e) { reject({file: file, why: "refused"}); return; }
      var w = {script: s, name: name, got: false, bad: false};
      waiting.push(w);
      function done(ok) {
        waiting.splice(waiting.indexOf(w), 1);
        if (s.parentNode) s.parentNode.removeChild(s);
        if (ok && w.got && !w.bad) resolve(w.value);
        else reject({file: file, path: path, why: ok ? "unreadable" : "not read"});
      }
      s.addEventListener("load", function () { done(true); });
      s.addEventListener("error", function () { done(false); });
      document.head.appendChild(s);
    });
  }
  SCG._request = request;

  function fixedPath(file, channel) {
    if (file === "status.js") return "../data/status.js";
    if (file === "build-status.js") return channel === "ptu" ? "../data/app/ptu/build-status.js" : "../data/app/build-status.js";
    if (file === "manifest.js") return "../data/app/" + channel + "/manifest.js";
    return null;
  }
  SCG._fixedPath = fixedPath;

  /* A fixed file, read again at every call (the refresh reads them at the same URL: PROOF.md section 3). */
  SCG.loadFixed = function (file, channel) {
    var p = fixedPath(file, channel || SCG.channel);
    if (!p) return Promise.reject({file: file, why: "refused"});
    return request(p, nameOfFile(file), file);
  };

  SCG.load = function (file) {
    if (file === "status.js" || file === "build-status.js" || file === "manifest.js") return SCG.loadFixed(file);
    var m = SCG.manifest;
    if (typeof file !== "string" || !DATA_FILE.test(file) || !m || !m.files ||
        !Object.prototype.hasOwnProperty.call(m.files, file)) {
      return Promise.reject({file: String(file), why: "refused"});
    }
    var key = SCG.channel + "/" + file, hash = m.files[file], c = cache[key];
    if (c && c.hash === hash) return c.promise;
    var pr = request("../data/app/" + SCG.channel + "/" + file, nameOfFile(file), file);
    cache[key] = {hash: hash, promise: pr};
    pr.catch(function (e) {
      if (cache[key] && cache[key].promise === pr) delete cache[key];
      SCG.cannotRead(e && e.file ? e.file : file);
    });
    return pr;
  };

  /* Drop every kept value whose hash differs in the new manifest (the refresh); returns the dropped names. */
  SCG._drop = function (oldM, newM, channel) {
    var gone = [];
    Object.keys(cache).forEach(function (key) {
      if (key.indexOf(channel + "/") !== 0) return;
      var f = key.slice(channel.length + 1);
      if (!newM || !newM.files || newM.files[f] !== cache[key].hash) { delete cache[key]; gone.push(f); }
    });
    return gone;
  };
  SCG._dropAll = function () { cache = {}; };

  /* Every key of manifest.files must be a plain data file name, or nothing is read. */
  SCG.checkManifest = function (m) {
    if (!m || typeof m !== "object" || !m.files || typeof m.files !== "object") return "manifest.js";
    var bad = Object.keys(m.files).filter(function (f) { return !DATA_FILE.test(f); });
    return bad.length ? bad[0] : null;
  };

  SCG.cannotRead = function (file) {
    if (!SCG.fault) SCG.fault = String(file);
    if (SCG.frame) SCG.frame.update();
  };

  SCG.user = function () { return SCG.channel === "ptu" ? null : userValue; };
  SCG._setUser = function (v) { userValue = v; };
  SCG.overlay = function (address) {
    var u = SCG.user();
    if (!u || !u.overlay || typeof address !== "string") return null;
    return Object.prototype.hasOwnProperty.call(u.overlay, address) ? u.overlay[address] : null;
  };

  SCG.onManifest = function (fn) {
    onM.push(fn);
    if (SCG.manifest && !SCG.fault) { try { fn(SCG.manifest); } catch (e) { /* the stage's own fault */ } }
  };
  SCG._manifestRead = function (m) {
    onM.forEach(function (fn) { try { fn(m); } catch (e) { /* the stage's own fault: the rest still run */ } });
  };

  SCG.block = function (name, fn) { blocks[name] = fn; };
  SCG.blockFor = function (name) { return Object.prototype.hasOwnProperty.call(blocks, name) ? blocks[name] : null; };

  SCG.setChannel = function (c) {
    if (c !== "live" && c !== "ptu") return;
    if (c !== "live" && SCG.channels.indexOf(c) < 0) return;
    if (c === SCG.channel) return;
    SCG.channel = c;
    SCG._dropAll();
    if (SCG.refresh) SCG.refresh({channel: true});
  };
})();
