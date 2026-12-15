/* SC Guide, core: dom.js (plan T854, stage S1).

   The only code that makes elements, text nodes and attributes (R-A6, the app's safety property).
   Data never becomes markup: text reaches the page only as a text node; an attribute only by a name
   from ATTRS below; `href` only a route the router built (#/...); `src` only a path the loader or
   dom.img built; an element only of a tag from TAGS (no script, iframe, object, embed, link, style, meta, base,
   form, img, svg...: a picture only by dom.img, the loader's script only by dom.script). No other file under
   guide/app/ may create an element or set an attribute. */
(function () {
  "use strict";
  var SCG = window.SCG;
  var ATTRS = ["class", "id", "title", "role", "type", "value", "placeholder", "alt", "colspan", "tabindex",
               "disabled", "hidden", "for", "href", "src"];
  var TAGS = ["a", "abbr", "article", "aside", "b", "br", "button", "caption", "code", "col", "colgroup", "dd", "del",
              "details", "dfn", "div", "dl", "dt", "em", "fieldset", "figcaption", "figure", "footer", "h1", "h2", "h3",
              "h4", "h5", "h6", "header", "hr", "i", "input", "ins", "kbd", "label", "legend", "li", "main", "mark",
              "meter", "nav", "ol", "optgroup", "option", "output", "p", "pre", "progress", "q", "s", "samp", "section",
              "select", "small", "span", "strong", "sub", "summary", "sup", "table", "tbody", "td", "textarea", "tfoot",
              "th", "thead", "time", "tr", "u", "ul", "var", "wbr"];
  var IMG = /^img\/[A-Za-z0-9._-]+\.(png|jpg|jpeg|webp)$/;
  var SCRIPT = /^\.\.\/data\/(status\.js|app\/build-status\.js|app\/(live|ptu)\/[a-z0-9_]+(\.[a-z0-9_-]+)*\.js)$/;
  var ADDR = /^[a-z_]+:[^\s#?&/\\]+$/;
  var MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  var MARK = {game: "game", seen: "seen", you: "you", ref: "ref", inf: "worked out", wo: "worked out"};
  var CHIPS = {"Current": "cur", "Planned": "plan", "On hold": "hold", "Done": "done", "Set aside": "aside",
               "Owned": "own", "Illegal": "illegal", "Crafted": "craft", "Not released": "unrel", "PTU": "ptu"};

  function text(s) { return document.createTextNode(s == null ? "" : String(s)); }

  function allowed(name) {
    return ATTRS.indexOf(name) >= 0 || /^aria-[a-z]+$/.test(name) || /^data-[a-z][a-z0-9-]*$/.test(name);
  }

  /* Set one attribute by name; refuses a name off the list, an href that is not a route, any src. */
  function attr(node, name, value) {
    if (!allowed(name)) throw new Error("attribute not allowed: " + name);
    if (name === "src") throw new Error("src is set only by the loader or dom.img");
    if (name === "href" && !/^#\//.test(String(value))) throw new Error("href must be a route");
    if (value === false || value == null) { node.removeAttribute(name); return node; }
    node.setAttribute(name, value === true ? "" : String(value));
    return node;
  }

  function add(node, child) {
    if (child == null || child === false) return;
    if (Array.isArray(child)) { child.forEach(function (c) { add(node, c); }); return; }
    if (typeof child === "string" || typeof child === "number") { node.appendChild(text(child)); return; }
    node.appendChild(child);
  }

  /* el(tag, cls, ...children): cls a class string, or an object of attributes ({class, title, ...}). */
  function el(tag, cls) {
    if (TAGS.indexOf(tag) < 0) throw new Error("element not allowed: " + tag);
    var node = document.createElement(tag);
    if (typeof cls === "string" && cls) node.setAttribute("class", cls);
    else if (cls && typeof cls === "object" && !(cls instanceof Node) && !Array.isArray(cls)) {
      Object.keys(cls).forEach(function (k) { attr(node, k, cls[k]); });
    }
    for (var i = 2; i < arguments.length; i++) add(node, arguments[i]);
    return node;
  }

  function unknown() { return el("span", {"class": "unk", title: "Not known"}, "?"); }

  function pad(n) { return (n < 10 ? "0" : "") + n; }

  /* An ISO day (2026-12-20), a day and time (2026-12-20 10:20 or 2026-12-20T10:20:00-08:00): words. */
  function dayWords(iso) {
    var m = /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2}))?/.exec(String(iso || ""));
    if (!m || +m[2] < 1 || +m[2] > 12) return null;
    var out = MONTHS[+m[2] - 1] + " " + (+m[3]);
    if (+m[1] !== new Date().getFullYear()) out += ", " + m[1];
    if (m[4] != null) {
      var h = +m[4], ap = h < 12 ? "AM" : "PM";
      out += ", " + ((h % 12) || 12) + ":" + m[5] + " " + ap;
    }
    return out;
  }
  function day(iso) { var w = dayWords(iso); return w == null ? unknown() : text(w); }

  function num(n) {
    if (n == null || n === "" || (typeof n === "number" && !isFinite(n))) return unknown();
    if (typeof n === "number") return text(n.toLocaleString("en-US"));
    return text(String(n));
  }

  function href(address) { return SCG.href(address); }

  function link(address, name) {
    if (address == null || !ADDR.test(String(address))) {
      return el("span", "gone", name == null ? String(address == null ? "?" : address) : String(name));
    }
    var label = name == null ? (SCG.nameOf(address) || address) : name;
    return el("a", {"class": "lnk", href: href(address)}, String(label));
  }

  function chip(word) {
    var k = CHIPS[word];
    return el("span", "chip" + (k ? " chip--" + k : ""), String(word == null ? "?" : word));
  }

  /* A mark: a known ({kind, what, when}) or [kind, detail]. Told apart by word and shape. */
  function mark(m) {
    var kind, rest = [];
    if (Array.isArray(m)) { kind = m[0]; if (m[1] != null && m[1] !== "") rest.push(String(m[1])); }
    else if (m && typeof m === "object") {
      kind = m.kind;
      if (m.what) rest.push(String(m.what));
      if (m.when) rest.push(dayWords(m.when) || String(m.when));
    }
    if (!Object.prototype.hasOwnProperty.call(MARK, kind)) return unknown();
    var cls = kind === "inf" ? "wo" : kind;
    return el("span", "mk mk--" + cls, el("b", null, MARK[kind]), el("span", null, rest.join(" · ")));
  }

  function bandWords(t) {
    var min = t[2], max = t[3];
    var range = (min == null ? "?" : Number(min).toLocaleString("en-US")) + " to " +
                (max == null ? "?" : Number(max).toLocaleString("en-US"));
    var ov = SCG.overlay(t[1]);
    var v = ov && ov.standing && typeof ov.standing.value === "number" ? ov.standing.value : null;
    if (v == null) return range;
    var where = (min != null && v < min) ? "below it" : (max != null && v > max) ? "above it" : "in it";
    return range + " (you: " + v.toLocaleString("en-US") + ", " + where + ")";
  }

  /* One token of a text or a cell. */
  function token(t) {
    if (t == null) return unknown();
    if (typeof t === "string" || typeof t === "number") return text(t);
    if (Array.isArray(t)) {
      if (t[0] === "b") return el("b", null, String(t[1] == null ? "" : t[1]));
      if (t[0] === "m") return mark([t[1], t[2]]);
      if (t[0] === "l") return link(t[1], t[2]);
      if (t[0] === "band") return text(bandWords(t));
    }
    return unknown();
  }

  /* A cell or a text: null is "?", a string is text, a list is tokens. */
  function tokens(cell) {
    var f = document.createDocumentFragment();
    if (cell == null) { f.appendChild(unknown()); return f; }
    if (!Array.isArray(cell)) { f.appendChild(token(cell)); return f; }
    cell.forEach(function (t) { f.appendChild(token(t)); });
    return f;
  }

  /* A picture the store names: img/<plain name>.<png|jpg|jpeg|webp>, live channel only. */
  function img(name, alt) {
    var ok = typeof name === "string" && IMG.test(name) && name.indexOf("..") < 0 && SCG.channel === "live";
    if (!ok) {
      return el("span", "picture-off", (alt ? String(alt) + " " : "") + "(picture not shown)");
    }
    var node = document.createElement("img");
    node.setAttribute("alt", alt == null ? "" : String(alt));
    node.setAttribute("src", "../data/user/" + name);
    return node;
  }

  /* The loader's script element; the path is checked again here. */
  function script(path, name) {
    if (!SCRIPT.test(path) || path.indexOf("..", 3) >= 0) throw new Error("not a data file: " + path);
    var s = document.createElement("script");
    s.setAttribute("data-put", name);
    s.setAttribute("src", path);
    return s;
  }

  /* The frame's line icons (back, fwd, search), drawn by the stylesheet: no picture is loaded. */
  function icon(name) { return el("span", {"class": "ic ic--" + name, "aria-hidden": "true"}); }

  function clear(node) { while (node.firstChild) node.removeChild(node.firstChild); return node; }

  SCG.dom = {el: el, text: text, tokens: tokens, mark: mark, link: link, chip: chip, unknown: unknown,
             day: day, dayWords: dayWords, num: num, img: img, attr: attr, clear: clear, icon: icon, script: script,
             ADDR: ADDR, TAGS: TAGS.slice()};
})();
