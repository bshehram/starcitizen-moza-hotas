/* SC Guide, core: store.js (plan T854, stage S1). localStorage, every key under the prefix "scg."
   (every file:// page of a browser profile shares one store: PROOF.md section 1). Only the theme, the last
   route and each section's filters are kept; no content (R-A9): with the store cleared nothing is missing. */
(function () {
  "use strict";
  var PREFIX = "scg.";
  function get(key, dflt) {
    try {
      var v = window.localStorage.getItem(PREFIX + key);
      return v == null ? dflt : JSON.parse(v);
    } catch (e) { return dflt; }
  }
  function set(key, value) {
    try { window.localStorage.setItem(PREFIX + key, JSON.stringify(value)); } catch (e) { /* storage off: nothing lost */ }
  }
  function remove(key) {
    try { window.localStorage.removeItem(PREFIX + key); } catch (e) { /* nothing to do */ }
  }
  window.SCG.store = {get: get, set: set, remove: remove, PREFIX: PREFIX};
})();
