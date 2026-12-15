/* SC Guide, core: scg.js (plan T854, stage S1). The SCG namespace, SCG.put, the loader, the channel.

   THE CONTRACT the other stages (S2 Knowledge, S3 You, S4 Changes, About, the PTU switch) build on:

   - SCG.put(name, value): takes the value for the script that is running (document.currentScript); the file
     x.y.js must put the name x.y. A put with no load waiting, or under another name, is dropped and the file
     counts as unreadable.
   - SCG.load(file, owner) -> Promise<value>: file is one of the three fixed files ("status.js", "build-status.js",
     "manifest.js") or a key of the current manifest's files that matches ^[a-z0-9_]+(\.[a-z0-9_-]+)*\.js$;
     anything else rejects ({file, why: "refused"}) without a request. One request per file per manifest hash; a
     value is kept until its hash changes. owner (optional) is the section route or group ("You") the file serves.
   - WHAT CANNOT BE READ (the lead's ruling on review T898, F1 and F2). Two kinds of fault:
     1. The whole window ("Cannot read the data files", SCG.fault): only when the manifest itself cannot be read
        (it loads but puts nothing or another name, one of its file names is not a plain data file name, or it
        is missing while status.js says the window tool read it). Cleared at the next refresh that reads a
        good manifest; the app then starts or shows its route again. status.js and build-status.js are read
        quietly: no file there is no fault.
     2. One file the manifest names that does not load (missing or refused: a script's error event cannot tell
        the two apart), or a name the manifest gives (a table's rows, a part of search.files) that the loader
        refuses: SCG.faults[file] = {owners, why, hash}. Only its owners fault: the sections of the table whose
        file it is (its rows, or a name "<table>.<part>.js"), Search for a part of search.files, Changes for
        changes.js and manifest.changes.files, else the owner the load named, else the section shown. An owner's
        section shows the "cannot read" box (data-state "cannotfile") in place of its view; the band says which
        file; every other section works. SCG.faultOf(route, group) -> the file or null.
     At each refresh that reads a manifest (R-A8), a fault whose file the manifest no longer names is cleared, a
     refused name it still gives stays, and every other faulted file is requested again (a new hash or the same)
     and cleared once it loads; the shown section is then shown again, so the user never reloads by hand. A
     table the manifest does not list at all, or lists as missing, is plan 4.13's "table missing" band and box.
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
   - SCG.dom: el(tag, cls, ...children) (tag one of SCG.dom.TAGS, else it throws; since T900), text(s), tokens(cellOrText) -> DocumentFragment (strings, b, m, l,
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
   when the window comes back to the front), SCG.fault (the whole window's fault: the file, or null),
   SCG.faults (the per-file faults), SCG.cannotRead(file, owner) (a per-file fault) and SCG.cannotReadAll(file)
   (the whole window's). */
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
    faults: {},
    route: null
  };
  var faults = SCG.faults;     // file -> {owners: [route or group], why, hash}
  function hasOwn(o, k) { return Object.prototype.hasOwnProperty.call(o, k); }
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

  /* The sections a file belongs to by the manifest: a table's (its rows name, or "<table>.<part>.js"), Search
     (a part of search.files), Changes (changes.js, changes.files). Empty for any other file. */
  function ownersOf(file, m) {
    var out = [];
    function add(s) { if (typeof s === "string" && s && out.indexOf(s) < 0) out.push(s); }
    if (!m || typeof m !== "object") return out;
    if (m.tables && typeof m.tables === "object") {
      Object.keys(m.tables).forEach(function (t) {
        var tb = m.tables[t];
        if (!tb || (tb.rows !== file && file.indexOf(t + ".") !== 0)) return;
        (Array.isArray(tb.kinds) ? tb.kinds : []).forEach(function (k) { if (m.kinds && hasOwn(m.kinds, k)) add(m.kinds[k]); });
      });
    }
    if (m.search && Array.isArray(m.search.files) && m.search.files.indexOf(file) >= 0) add("search");
    if (file === "changes.js" || (m.changes && Array.isArray(m.changes.files) && m.changes.files.indexOf(file) >= 0)) add("changes");
    return out;
  }
  SCG._ownersOf = ownersOf;

  SCG.load = function (file, owner) {
    if (file === "status.js" || file === "build-status.js" || file === "manifest.js") return SCG.loadFixed(file);
    var m = SCG.manifest;
    if (typeof file !== "string" || !DATA_FILE.test(file) || !m || !m.files ||
        !Object.prototype.hasOwnProperty.call(m.files, file)) {
      /* F3 (review T898): a name the manifest gives that is refused faults its section; any other refused
         name (a view's slip, the console) only rejects. */
      if (owner || ownersOf(String(file), m).length) cannotRead(String(file), owner, "refused", undefined);
      return Promise.reject({file: String(file), why: "refused"});
    }
    return loadNamed(file, owner, false);
  };

  /* A file the manifest names. A faulted file is not asked for again under the same hash (only the refresh's
     retry asks), so a section shown again does not re-request a file that failed; the new owner is noted. */
  function loadNamed(file, owner, retry) {
    var m = SCG.manifest, key = SCG.channel + "/" + file, hash = m.files[file], c = cache[key];
    if (!retry && hasOwn(faults, file) && faults[file].hash === hash) {
      cannotRead(file, owner, faults[file].why, hash);
      return Promise.reject({file: file, why: faults[file].why});
    }
    if (c && c.hash === hash) return c.promise;
    var pr = request("../data/app/" + SCG.channel + "/" + file, nameOfFile(file), file);
    cache[key] = {hash: hash, promise: pr};
    pr.catch(function (e) {
      if (cache[key] && cache[key].promise === pr) delete cache[key];
      cannotRead(file, owner, e && e.why ? e.why : "not read", hash);
    });
    return pr;
  }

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
  SCG._dropAll = function () {                    // a channel switch: the other channel's files and faults
    cache = {};
    Object.keys(faults).forEach(function (f) { delete faults[f]; });
  };

  /* Every key of manifest.files must be a plain data file name, or nothing is read. */
  SCG.checkManifest = function (m) {
    if (!m || typeof m !== "object" || !m.files || typeof m.files !== "object") return "manifest.js";
    var bad = Object.keys(m.files).filter(function (f) { return !DATA_FILE.test(f); });
    return bad.length ? bad[0] : null;
  };

  /* A per-file fault (kind 2 of the contract). Owners: the manifest's, the load's, else the section shown. */
  function cannotRead(file, owner, why, hash) {
    var f = hasOwn(faults, file) ? faults[file] : (faults[file] = {owners: [], why: why || "not read", hash: hash});
    f.why = why || f.why;
    f.hash = hash;
    var owners = ownersOf(file, SCG.manifest);
    if (owner) owners.push(String(owner));
    if (!owners.length && !f.owners.length && SCG.shownSection && SCG.shownSection()) owners.push(SCG.shownSection());
    owners.forEach(function (o) { if (f.owners.indexOf(o) < 0) f.owners.push(o); });
    if (SCG.frame) SCG.frame.update();
  }
  SCG.cannotRead = function (file, owner) {
    var m = SCG.manifest, f = String(file);
    cannotRead(f, owner, "not read", m && m.files && hasOwn(m.files, f) ? m.files[f] : undefined);
  };
  /* The whole window's fault (kind 1): the manifest cannot be read. */
  SCG.cannotReadAll = function (file) {
    if (!SCG.fault) SCG.fault = String(file);
    if (SCG.frame) SCG.frame.update();
  };
  /* The file a section cannot read (its route or its group among a fault's owners), or null. */
  SCG.faultOf = function (route, group) {
    var files = Object.keys(faults);
    for (var i = 0; i < files.length; i++) {
      var o = faults[files[i]].owners;
      if (o.indexOf(route) >= 0 || (group && o.indexOf(group) >= 0)) return files[i];
    }
    return null;
  };

  /* At a refresh that read the manifest m (R-A8): resolves with the files whose fault was cleared. */
  SCG._retryFaults = function (m) {
    return Promise.all(Object.keys(faults).map(function (file) {
      var named = !!(m && m.files && hasOwn(m.files, file));
      if (!named && !ownersOf(file, m).length) { delete faults[file]; return file; }
      if (!named || !DATA_FILE.test(file)) return null;            // a refused name the manifest still gives
      return loadNamed(file, null, true).then(function () { delete faults[file]; return file; },
                                              function () { return null; });
    })).then(function (l) { return l.filter(function (f) { return f !== null; }); });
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
