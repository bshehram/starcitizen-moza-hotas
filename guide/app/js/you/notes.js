/* SC Guide, You: notes.js (plan T854, stage S3; T893). Notes (#/notes, #/notes/<topic>, #/notes/note:<id>):
   the topics with their counts of current notes (a rail in landscape, a wrapped row in portrait: the
   stylesheet's .notes-g), then the open topic's notes: the text with its marks, the day it is as of, and
   "About:" links. A superseded note shows only with the switch "Show superseded", dimmed and struck, with
   "replaced by" and the note whose `replaces` names it. A route to a superseded note turns the switch on. */
(function () {
  "use strict";
  var SCG = window.SCG, D = SCG.dom, el = D.el;
  var view = null, drawnFor = null, drawnChannel = null, drawnKey = null;
  var topic = null, noteId = null, showOld = false, data = null;

  function Y() { return SCG.you; }
  function arr(v) { return Array.isArray(v) ? v : []; }

  function load() {
    var m = SCG.manifest;
    if (!m || !m.files || !Object.prototype.hasOwnProperty.call(m.files, "notes.js")) return Promise.resolve({topics: []});
    return SCG.load("notes.js");
  }

  function topicsPane(topics, cur) {
    var p = SCG.pane({cap: "Topics", flush: true, cls: "topics"});
    topics.forEach(function (t) {
      var n = arr(t.notes).filter(function (x) { return x.status === "current"; }).length;
      p.body.appendChild(el("a", {"class": "cat" + (t.topic === cur ? " is-on" : ""), href: "#/notes/" + encodeURIComponent(t.topic), "data-topic": t.topic},
                            el("span", null, D.tokens(t.title)), el("span", "n", String(n))));
    });
    if (!topics.length) p.body.appendChild(el("p", "empty1", "No notes yet."));
    return p.el;
  }

  function noteEl(t, n) {
    var old = n.status === "superseded";
    var by = old ? arr(t.notes).filter(function (x) { return x.replaces === n.id; })[0] : null;
    var about = arr(n.about);
    return el("div", {"class": "note" + (old ? " is-old" : "") + (n.id === noteId ? " is-sel" : ""), "data-note": String(n.id)},
              el("p", "note__t", D.tokens(n.text)),
              el("p", "note__about",
                 n.as_of ? ["As of ", D.day(n.as_of)] : null,
                 about.length ? [n.as_of ? " · " : null, "About: ", about.map(function (a, i) { return [i ? ", " : null, Y().addr(a)]; })] : null,
                 old ? [" · ", el("b", null, "replaced by"), " ", by ? D.link("note:" + by.id, Y().words(by.text)) : D.unknown()] : null));
  }

  function notesPane(t) {
    var p = SCG.pane({cap: t ? Y().words(t.title) : "Notes", cls: "notes-pane"});
    var notes = t ? arr(t.notes) : [];
    var cur = notes.filter(function (n) { return n.status === "current"; });
    var old = notes.filter(function (n) { return n.status === "superseded"; });
    var sw = el("button", {"class": "fl fl--tg" + (showOld ? " is-set" : ""), type: "button", "aria-pressed": showOld ? "true" : "false", "data-switch": "superseded"},
                "Show superseded");
    sw.addEventListener("click", function () { showOld = !showOld; draw(true); });
    var count = el("span", "count", el("b", null, String(cur.length)), " notes" + (t ? " on " + Y().words(t.title).toLowerCase() : ""),
                   old.length ? " · " + old.length + " superseded " + (showOld ? "shown" : "hidden") : null);
    p.el.insertBefore(el("div", "filters", sw, count), p.body);
    var doc = el("div", "doc");
    notes.forEach(function (n) { if (n.status === "current" || (showOld && n.status === "superseded")) doc.appendChild(noteEl(t, n)); });
    if (!t) doc.appendChild(el("p", "empty1", topic ? "No topic “" + topic + "” in your notes." : "No notes yet."));
    p.body.appendChild(doc);
    return p.el;
  }

  function draw(keep) {
    var u = SCG.user(), body = view.body;
    var top = keep && body.querySelector(".notes-pane .pane__b") ? body.querySelector(".notes-pane .pane__b").scrollTop : 0;
    drawnFor = u; drawnChannel = SCG.channel; drawnKey = topic + "|" + noteId + "|" + showOld;
    D.clear(body);
    if (!u) { Y().setClass(body, "youbody notes-none"); Y().setText(view.where, ""); Y().noStore(body); return; }
    var topics = arr(data && data.topics);
    if (noteId) {
      topics.forEach(function (t) {
        arr(t.notes).forEach(function (n) {
          if (n.id === noteId) { topic = t.topic; if (n.status === "superseded") showOld = true; }
        });
      });
      drawnKey = topic + "|" + noteId + "|" + showOld;
    }
    if (!topic && topics.length) topic = topics[0].topic;
    var t = topics.filter(function (x) { return x.topic === topic; })[0] || null;
    Y().setClass(body, "youbody notes two notes-g");
    var n = t ? arr(t.notes).filter(function (x) { return x.status === "current"; }).length : 0;
    Y().setText(view.where, t ? Y().words(t.title) + " · " + n : "");
    body.appendChild(topicsPane(topics, topic));
    body.appendChild(notesPane(t));
    var nb = body.querySelector(".notes-pane .pane__b");
    if (nb) nb.scrollTop = top;
    Y().namesLater(function () { draw(true); });
    if (noteId) {
      var a = body.querySelector("[data-note='" + String(noteId).replace(/['\\]/g, "") + "']");
      if (a) a.scrollIntoView({block: "start"});
    }
  }

  SCG.section("notes", {
    mount: function (host) { view = Y().mount(host, "notes"); },
    show: function (state, r) {
      var rest = r && r.rest ? r.rest : "";
      noteId = /^note:/.test(rest) ? rest.slice(5) : null;
      if (rest && !noteId) topic = rest;
      if (state && typeof state.old === "boolean" && drawnFor == null) showOld = state.old;
      var key = topic + "|" + noteId + "|" + showOld;
      if (drawnFor === SCG.user() && drawnChannel === SCG.channel && key === drawnKey && view.body.firstChild) return;
      var u = SCG.user();
      (u ? load() : Promise.resolve(null)).then(function (v) {
        data = v;
        draw(false);
        var nb = view.body.querySelector(".notes-pane .pane__b");
        if (nb && state && typeof state.scroll === "number" && state.topic === topic && !noteId) nb.scrollTop = state.scroll;
      }, function () { /* the loader sets the fault */ });
    },
    hide: function () {},
    state: function () {
      var nb = view && view.body.querySelector(".notes-pane .pane__b");
      return {topic: topic, old: showOld, scroll: nb ? nb.scrollTop : 0};
    }
  });
})();
