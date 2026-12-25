  /* ---- The blueprints on a page of their own (tools/pages.py): what each takes to craft, and which jobs give it.
     A row is a model with its finishes, each a blueprint of its own (tools/alone/blueprints.py makes the data and says its rules).
     The search rules the list while it holds letters; else what is set does: a kind or one part of it, a size, a material, who
     gives the job, "from a contract". What is set and the opened rows stand in the address, the one opened last at its head:
     #agni&also=colossus.yeager&kind=ship-parts&part=quantum-drive&size=s3&uses=beryl&by=ftl-courier&from=contract */
  const BX_PAGE = 50, BX_SHIP = ["ship components", "ship weapons"];

  // ---- the data, made ready once
  const bxPlain = (s) => s.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f]/g, "").replace(/[^a-z0-9]+/g, " ").trim();      // letters and figures, a space between two words
  const bxOne = (list) => list.filter((x, i) => list.indexOf(x) === i);
  const bxMany = (n, one, many) => n.toLocaleString("en-US") + " " + (n === 1 ? one : many || one + "s");
  const bxById = new Map(DATA.rows.map((r) => [r.id, r])), bxSizes = bxOne(DATA.rows.map((r) => r.size).filter(Boolean)).sort();
  for (const r of DATA.rows) {
    r.key = bxPlain(r.name);
    r.tight = r.key.replace(/ /g, "");                         // "p6lr" finds the P6-LR
    r.uses = new Set(r.needs.map((n) => n.what));
    r.any = r.needs.length > 1 && r.needs.every((n) => n.choice);      // the crafter takes one of them
    r.sum = [];                                                // a material that goes into two parts of a thing is said once in a closed row
    for (const n of r.needs) {
      const v = parseFloat(n.amount), unit = n.amount.slice(n.amount.indexOf(" ") + 1), was = r.any ? null : r.sum.find((s) => s.what === n.what && s.unit === unit);
      if (was) was.v = Math.round((was.v + v) * 1e4) / 1e4;
      else r.sum.push({ what: n.what, v: v, unit: unit });
    }
    for (const o of r.of) {
      o.key = bxPlain(o.finish);
      o.full = o.finish ? r.key + " " + o.key : r.key;
      o.by = new Set(o.jobs.map((j) => DATA.jobs[j].giver));
    }
    r.finishes = bxOne(r.of.map((o) => o.finish));             // two blueprints of one name and one finish are one word here
  }

  // ---- what is set. `kind` and `part`, `uses` and `by` are the data's own objects
  const bx = { kind: null, part: null, size: null, uses: null, by: null, from: false, q: "", show: BX_PAGE, open: [] };      // `open`: ids, the last opened at the end
  function bxOf(r, but) {                                      // the blueprints of a row that what is set lets through; `but`: as if that one were not set
    if (but !== "kind" && ((bx.kind && r.kind !== bx.kind.kind) || (bx.part && r.part !== bx.part.name))) return [];
    if (but !== "kind" && but !== "size" && bx.size && r.size !== bx.size) return [];
    if (but !== "uses" && bx.uses && !r.uses.has(bx.uses.name)) return [];
    return r.of.filter((o) => (but === "by" || !bx.by || o.by.has(bx.by.name)) && (but === "from" || !bx.from || o.jobs.length));
  }
  const bxCount = (list) => list.reduce((n, x) => n + x.of.length, 0);
  const bxSet = (but) => DATA.rows.map((r) => ({ r: r, of: bxOf(r, but) })).filter((x) => x.of.length);      // by name, as the data stands

  // ---- the search: the name first (its beginning, a word's beginning, inside), then a finish, then name and finish together.
  // Among equals a gun stands before its magazine or battery, else by name
  function bxFind(text) {
    const q = bxPlain(text), tight = q.replace(/ /g, ""), out = [];
    if (!q) return out;
    const word = (key) => (" " + key).includes(" " + q);
    for (const r of DATA.rows) {
      const at = r.key.startsWith(q) ? 0 : word(r.key) ? 1 : tight.length > 2 && r.tight.includes(tight) ? 2 : 9;
      if (at < 9) { out.push({ r: r, of: r.of, at: at }); continue; }
      let of = r.of.filter((o) => o.finish && word(o.key));
      if (!of.length) of = r.of.filter((o) => o.finish && word(o.full));
      if (of.length) out.push({ r: r, of: of, at: 3, hit: bxOne(of.map((o) => o.finish)) });
    }
    const load = (x) => (x.r.part === "Magazine" ? 1 : 0);
    return out.sort((a, b) => a.at - b.at || load(a) - load(b));
  }
  function bxLines(text) {                                     // what else the letters fit, each a line to press: a material, who gives a job, a kind or a part
    const q = bxPlain(text);
    if (q.length < 2) return [];
    const fit = (x) => (" " + bxPlain(x.name)).includes(" " + q);
    return [
      ...DATA.materials.filter(fit).map((m) => ({ icon: "box", name: m.name, say: bxMany(m.n, "blueprint needs it", "blueprints need it"), set: { uses: m } })),
      ...DATA.givers.filter(fit).map((g) => ({ icon: "doc", name: g.name, say: "gives " + bxMany(g.n, "blueprint"), set: { by: g } })),
      ...DATA.kinds.flatMap((k) => [{ x: k, set: { kind: k, part: null, size: null } }, ...k.parts.map((p) => ({ x: p, set: { kind: k, part: p, size: null } }))])
        .filter((l) => fit(l.x)).map((l) => ({ icon: null, name: l.x.name, say: bxMany(l.x.n, "blueprint"), set: l.set })),
    ].slice(0, 6);
  }

  // ---- the words
  const bxWhat = (r) => [r.part, r.more, r.size].filter(Boolean).join(" · ");
  const bxGivers = (of) => bxOne(of.flatMap((o) => o.jobs.map((j) => DATA.jobs[j].giver)));
  function bxRule(jobs) {                                      // what "one of 12" means
    const n = bxOne(jobs.map((j) => j.of));
    if (!n.length) return null;
    if (n.length > 1) { const m = Math.max(...n); return "A job gives one blueprint out of its list: “one of " + m + "” is a list of " + m + "."; }
    return n[0] === 1 ? "A job of this kind gives this blueprint, always." : "A job of this kind gives one blueprint out of a list of\u00a0" + n[0] + ".";
  }

  // ---- the page. `bxU`: its nodes
  const bxU = {}, bxRows = new Map();                          // the rows that stand now: id -> { x, li }
  const bxButton = (cls, press, ...kids) => {
    const b = h("button", cls, ...kids);
    b.type = "button";
    b.addEventListener("click", () => guarded("press", press));
    return b;
  };
  function bxSeg(cls, label, press) {                          // one of a few: [{ v, name, n }] put by `put`
    const node = h("div", "seg " + cls), at = new Map();
    node.setAttribute("role", "radiogroup");
    node.setAttribute("aria-label", label);
    return { node: node, put: (opts, now) => {
      for (const o of opts) {
        if (!at.has(o.v)) {
          const i = h("input", ""), n = h("small", "");
          i.type = "radio";
          i.name = cls;
          i.addEventListener("change", () => guarded("press", () => press(o.v)));
          at.set(o.v, { i: i, n: n, node: h("label", "seg__b", i, o.name, n) });
        }
        const b = at.get(o.v);
        b.i.checked = o.v === now;
        b.i.disabled = o.n === 0 && o.v !== now;
        setText(b.n, o.n === undefined ? "" : o.n.toLocaleString("en-US"));
        show(b.n, o.n !== undefined);
      }
      const want = opts.map((o) => at.get(o.v).node);
      if (want.length !== node.children.length || want.some((n, i) => n !== node.children[i])) node.replaceChildren(...want);
    } };
  }

  // the picker: its buttons are made once, so a press keeps the keyboard's place
  function bxPicker() {
    const b = (cls, name, set) => {
      const n = h("small", ""), node = bxButton("bp-k" + cls, () => bxChange({ size: null, ...set }), name, n);
      return { node: node, n: n };
    };
    const all = b(" bp-k--whole", "All", { kind: null, part: null });
    bxU.kinds = [{ ...all, box: h("div", "bp-kind bp-kind--all", all.node), k: null, p: null }];
    for (const k of DATA.kinds) {
      const whole = b(" bp-k--whole", k.name, { kind: k, part: null }), parts = k.parts.map((p) => ({ ...b("", p.name, { kind: k, part: p }), k: k, p: p }));
      bxU.kinds.push({ ...whole, box: h("div", "bp-kind", whole.node, h("div", "bp-parts", parts.map((p) => p.node))), k: k, p: null }, ...parts);
    }
    return h("div", "bp-kinds", bxU.kinds.filter((x) => x.box).map((x) => x.box));
  }
  const bxUpright = window.matchMedia("(max-width: 46.89em)"), bxNarrow = window.matchMedia("(max-width: 22em)");      // blueprints.css has both. There a kind beside the search leaves its box room for one word, and here nothing leaves it more
  const bxWords = () => { bxU.bar.node.querySelector("input").placeholder = bxNarrow.matches || (bxUpright.matches && bx.kind) ? "Find" : "Find a name or material"; };
  function bxDrawPicker() {
    const n = new Map(), left = bxSet("kind");
    for (const x of left) for (const key of [x.r.kind, x.r.kind + "/" + x.r.part]) n.set(key, (n.get(key) || 0) + x.of.length);
    for (const b of bxU.kinds) {
      const c = !b.k ? bxCount(left) : n.get(b.p ? b.k.kind + "/" + b.p.name : b.k.kind) || 0, on = bx.kind === b.k && bx.part === b.p;
      setText(b.n, c.toLocaleString("en-US"));
      b.node.classList.toggle("is-on", on);
      b.node.setAttribute("aria-pressed", String(on));
      b.node.disabled = !c && !on;
      if (b.p) show(b.node, c > 0 || on);                      // a part with none is not there, a kind with none is pale
      if (b.box) b.box.classList.toggle("is-on", !!b.k && bx.kind === b.k);
    }
    bxU.picker.classList.toggle("is-off", !!bx.q);
    bxU.bar.at((bx.part || bx.kind || { name: "All" }).name, !!bx.q);
    bxWords();
    const off = (key, icon_) => bx[key] && bxButton("bp-set", () => bxChange({ [key]: null }), icon(icon_, "bp-ic"), h("span", "bp-set__n", bx[key].name), icon("x"));
    const sets = [off("uses", "box"), off("by", "doc")].filter(Boolean);
    for (const s of sets) s.setAttribute("aria-label", "Take off " + s.textContent);
    bxU.sets.replaceChildren(...sets);
    document.documentElement.classList.toggle("has-set", sets.length > 0);      // blueprints.css: the bar is a line higher on a phone
  }

  function bxDrawHead(list) {
    const at = bx.part || bx.kind, m = bx.uses && bx.uses.name, g = bx.by && bx.by.name, n = bxCount(list), b = bxMany(n, "blueprint");
    show(bxU.head, !bx.q);
    show(bxU.about, !bx.q);                                    // its box in landscape
    show(bxU.say, n > 0);
    setText(bxU.title, at ? at.name : m || g || "All blueprints");
    let say = !at && !m && g ? "Gives " + b : b + (g ? " from " + g : "") + (m ? (n === 1 ? " needs " : " need ") + (at ? m : "it") : "");
    if (bx.from && !g) say += (m ? " and come" + (n === 1 ? "s" : "") : "") + " from a contract";
    setText(bxU.say, say + ", " + bxMany(list.length, "model"));
  }
  function bxDrawSwitches() {
    const all = bxSet("from");
    show(bxU.from.node, !bx.by);                               // all that a giver gives comes from a contract
    bxU.from.put([{ v: false, name: "All", n: bxCount(all) }, { v: true, name: "From a contract", n: all.reduce((n, x) => n + x.of.filter((o) => o.jobs.length).length, 0) }], bx.from);
    const has = bx.kind && BX_SHIP.includes(bx.kind.kind) ? bxOne(bxSet("size").map((x) => x.r.size)) : [];
    const sizes = has.length > 1 || !!bx.size;
    show(bxU.size.node, sizes);
    show(bxU.switches, !bx.q && bxList.length > 0 && (sizes || !bx.by));
    bxU.size.put([{ v: null, name: "Any size" }, ...bxSizes.filter((s) => has.includes(s) || s === bx.size).map((s) => ({ v: s, name: s }))], bx.size);
  }

  // a row, closed
  function bxBy(x) {
    const r = x.r, of = x.hit ? x.of : r.of, by = bxGivers(of), me = !bx.q && bx.by && by.includes(bx.by.name) ? bx.by.name : null, start = of.some((o) => o.start);      // a finish was typed: the line speaks of that one
    const who = me ? h("span", "bp-g is-yes", icon("doc"), h("span", "", me, by.length > 1 ? h("small", "", " and " + bxMany(by.length - 1, "other")) : null))
      : by.length ? h("span", "bp-g is-yes", icon("doc"), h("span", "", by.length === 1 ? by[0] : bxMany(by.length, "giver")))
        : start ? h("span", "bp-g is-start", icon("check"), h("span", "", "You start with it")) : h("span", "bp-g is-no", icon("doc"), h("span", "", "No contract"));
    const all = r.finishes.length, n = bxOne(r.of.filter((o) => (me ? o.by.has(me) : o.jobs.length)).map((o) => o.finish)).length;      // how many of its finishes a contract gives, or the giver that is set
    const fin = all < 2 || x.hit ? null : h("span", "bp-f", !n ? all + " finishes" : (n === all ? "all " : n + " of ") + all + " finishes");
    return h("span", "bp-by", who, fin, x.hit ? h("span", "bp-f bp-f--hit", x.hit.length > 1 ? "Finishes: " : "Finish: ", h("b", "", x.hit.slice(0, 3).join(", ") + (x.hit.length > 3 ? " and " + (x.hit.length - 3) + " more" : ""))) : null);
  }
  function bxRow(x) {
    const r = x.r, open = bx.open.includes(r.id), m = !bx.q && bx.uses ? bx.uses.name : null;
    const time = r.time ? h("span", "bp-t", icon("clock"), h("span", "", r.time)) : null;
    if (time) time.title = "To craft it";
    const b = bxButton("bp-row__b", () => bxTurn(r.id),
      h("span", "bp-id", h("span", "bp-n", r.name), h("span", "bp-w", h("span", "", bxWhat(r)), time)),
      h("span", "bp-needs", r.sum.map((s, i) => h("span", "bp-need" + (s.what === m ? " is-hit" : ""), r.any && i ? h("i", "", "or ") : null, h("b", "", s.what), " " + s.v + "\u00a0" + s.unit))),
      bxBy(x), icon("down", "bp-v"));
    b.setAttribute("aria-expanded", String(open));
    if (open) b.title = "Close";
    const li = h("li", "bp-row" + (open ? " is-open" : ""), b, open ? bxOpened(r, x.hit || []) : null);
    li.dataset.id = r.id;
    bxRows.set(r.id, { x: x, li: li });
    return li;
  }

  // a row, opened: what it takes, who gives it
  function bxOpened(r, hit) {                                  // `hit`: the finishes that were typed; what gives them stands first
    const m = !bx.q && bx.uses ? bx.uses.name : null, me = !bx.q && bx.by ? bx.by.name : null, name = (f) => f || "Plain";
    const takes = h("section", "bp-takes", h("h2", "cap", r.any ? "Takes one of these" : "Takes"),
      h("ul", "", r.needs.map((n) => h("li", "bp-m" + (n.what === m ? " is-hit" : ""), h("b", "bp-m__n", n.what), h("span", "bp-m__f", n.for), h("span", "bp-m__a", n.amount.replace(" ", "\u00a0")),
        n.quality ? h("span", "bp-m__q", "quality " + n.quality + " or more") : null, n.choice && !r.any ? h("span", "bp-m__q", "one of several: the crafter chooses") : null))),
      r.moves.length ? h("p", "bp-better", h("span", "", "Better quality improves: "), r.moves.map((w) => w.toLowerCase()).join(", ")) : null);
    const typed = new Set(r.of.filter((o) => hit.includes(o.finish)).flatMap((o) => o.jobs));
    const jobs = bxOne(r.of.flatMap((o) => o.jobs)).map((i) => ({ ...DATA.jobs[i], i: i })).sort((a, b) => typed.has(b.i) - typed.has(a.i) || (b.giver === me) - (a.giver === me) || a.i - b.i);
    const many = r.finishes.length > 1, by = bxOne(jobs.map((j) => j.giver)), start = r.of.find((o) => o.start);
    const given = bxOne(r.of.filter((o) => o.jobs.length || o.start).map((o) => o.finish)), none = r.finishes.filter((f) => !given.includes(f));
    const line = (j) => {
      const fin = many ? bxOne(r.of.filter((o) => o.jobs.includes(j.i)).map((o) => name(o.finish))) : [];
      return h("li", "bp-j", h("span", "bp-j__w", j.what), h("span", "bp-j__o", j.of === 1 ? "always this" : ["one of ", h("b", "", String(j.of))]),
        h("span", "bp-j__f", [j.where.join(", "), j.rank ? "from " + j.rank : null, j.how].filter(Boolean).map((f) => h("span", "", f)), j.law === "Unlawful" ? h("span", "bp-un", icon("warn"), "Unlawful") : null),
        j.chance < 1 ? h("span", "bp-j__c", "Only 1 job in " + Math.round(1 / j.chance) + " gives a blueprint") : null,
        fin.length ? h("span", "bp-j__fin", fin.length > 1 ? "Finishes: " : "Finish: ", h("b", typed.has(j.i) ? "is-hit" : "", fin.join(", "))) : null);
    };
    const gives = h("section", "bp-gives", h("h2", "cap", "Who gives it"),
      start ? h("p", "bp-start", icon("check"), h("span", "", many ? ["Everyone starts with the ", h("b", "", name(start.finish).toLowerCase()), " one."] : "Everyone starts with this blueprint.")) : null,
      jobs.length ? h("p", "bp-rule", bxRule(jobs)) : null,
      by.map((g) => h("div", "bp-giver", h("div", "bp-giver__h", h("h3", "bp-giver__n", icon("doc"), h("span", "", g)), bxContracts(g, r.id)), h("ul", "", jobs.filter((j) => j.giver === g).map(line)))),
      !jobs.length && !start ? h("p", "bp-rule", many ? "No contract of this build gives any of its " + r.finishes.length + " finishes." : "No contract of this build gives this blueprint.") : null,
      many && none.length ? h("div", "bp-rest", h("h3", "", given.length ? "No contract gives " + (none.length === 1 ? "this finish" : "these " + none.length + " finishes") : "Its finishes"), h("p", "", none.map(name).join(", "))) : null);
    return h("div", "bp-open", takes, gives);
  }
  function bxContracts(giver, row) {                           // to the giver's contracts that give this one, on the page of the contracts, once there is one
    const g = DATA.givers.find((x) => x.name === giver), to = g && alone.page("contracts", "#by=" + g.id + "&gives=" + row);
    if (!to) return null;
    const a = h("a", "bp-to", "Contracts");
    a.href = to;
    a.setAttribute("aria-label", "The contracts of " + giver);
    return a;
  }

  // nothing here: what is set, each with its way off
  function bxNothing() {
    const back = (words, press) => bxButton("pbtn pbtn--quiet", press, icon("x"), words);
    if (bx.q) return h("div", "bp-none", h("p", "bp-none__t", "Nothing is called “" + bx.q + "”."), h("p", "bp-none__s", "Try a part of the name, a finish, a material or who gives the job."), back("Clear the search", () => bxChange({})));
    const at = bx.part || bx.kind, says = [bx.uses && "needs " + bx.uses.name, bx.by && "comes from " + bx.by.name, bx.from && !bx.by && "comes from a contract", bx.size && "is " + bx.size].filter(Boolean);
    return h("div", "bp-none", h("p", "bp-none__t", (at ? "None of these " : "Nothing ") + says.join(" and ") + "."),
      h("div", "bp-none__b", bx.uses ? back("Take off " + bx.uses.name, () => bxChange({ uses: null })) : null, bx.by ? back("Take off " + bx.by.name, () => bxChange({ by: null })) : null,
        at ? back("All kinds", () => bxChange({ kind: null, part: null, size: null })) : null, bx.from ? back("With no contract too", () => bxChange({ from: false })) : null));
  }

  // ---- the list
  const bxStick = () => parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0;      // how much stands still at the top
  let bxList = [];
  function bxDraw() {
    bxList = bx.q ? bxFind(bx.q) : bxSet();
    if (!bx.q) bx.open = bx.open.filter((id) => bxList.some((x) => x.r.id === id));      // one opened in a search may not be among what is set
    const lines = bx.q ? bxLines(bx.q) : [];
    bxDrawPicker();
    bxDrawHead(bxList);
    bxDrawSwitches();
    show(bxU.lines, lines.length > 0);
    bxU.lines.replaceChildren(...lines.map((l) => h("li", "", bxButton("bp-hit" + (l.icon ? "" : " bp-hit--kind"), () => bxPress(l.set), l.icon ? icon(l.icon, "bp-ic") : h("span", "bp-ic"), h("span", "bp-hit__n", l.name), h("span", "bp-hit__s", l.say), icon("down", "bp-go")))));
    show(bxU.found, !!bx.q && bxList.length > 0);
    setText(bxU.foundSay, bxMany(bxCount(bxList), "blueprint") + ", " + bxMany(bxList.length, "model"));
    show(bxU.cols, !bx.q && bxList.length > 0);
    bxRows.clear();
    bxU.list.replaceChildren(...bxList.slice(0, bx.show).map(bxRow));
    bxDrawEnd(lines);
  }
  function bxDrawEnd(lines) {
    const rest = bxList.length - bx.show;
    bxU.end.replaceChildren(...(!bxList.length && !lines.length ? [bxNothing()] : rest > 0
      ? [bxButton("pbtn pbtn--quiet bp-more", bxMore, icon("down"), rest > BX_PAGE ? "Show " + BX_PAGE + " more of " + rest.toLocaleString("en-US") : "Show the last " + rest)] : []));
  }
  function bxMore() {                                          // the next ones under the others; the keyboard goes on at the first of them
    const from = bx.show;
    bx.show += BX_PAGE;
    const more = bxList.slice(from, bx.show).map(bxRow);
    bxU.list.append(...more);
    bxDrawEnd([]);
    more[0].firstChild.focus({ preventScroll: true });
  }
  function bxAgain(id) {                                       // one row anew, in its place
    const was = bxRows.get(id);
    if (!was) return;
    const held = was.li.contains(document.activeElement);
    was.li.replaceWith(bxRow(was.x));
    if (held) bxRows.get(id).li.firstChild.focus({ preventScroll: true });
  }
  function bxTurn(id) {                                        // a row opened or closed; more than one may stand open. Closed from deep inside, its line comes to stand at the top
    const open = !bx.open.includes(id);
    bx.open = bx.open.filter((x) => x !== id).concat(open ? [id] : []);
    bxAgain(id);
    const li = bxRows.get(id).li;
    if (!open && li.getBoundingClientRect().top < bxStick()) alone.top(li);
    bxWrite();
  }

  // ---- what is set, changed: the search goes, the list begins anew, and the page goes up to where the bar stands
  function bxUp() {
    const y = bxU.page.getBoundingClientRect().top;
    if (y < 0) window.scrollBy(0, y);
  }
  function bxChange(to) {
    Object.assign(bx, to, { q: "", show: BX_PAGE, open: [] });
    bxU.bar.text("");
    bxU.bar.shut();
    bxDraw();
    bxWrite();
    bxUp();
  }
  function bxPress(set) {                                      // a line of the search. What would leave nothing beside it goes: the kind first, then the other one
    const was = { ...bx }, to = { ...set };
    Object.assign(bx, to);
    if (!("kind" in set) && !bxSet().length) Object.assign(bx, Object.assign(to, { kind: null, part: null, size: null }));
    if (!bxSet().length) Object.assign(bx, Object.assign(to, "uses" in set ? { by: null } : "by" in set ? { uses: null } : { uses: null, by: null }));
    if (!bxSet().length) Object.assign(to, { from: false });
    Object.assign(bx, was);
    bxChange(to);
  }
  function bxQuery(text) {                                     // what is set and open is only out of sight: it is back when the letters go
    Object.assign(bx, { q: text, show: BX_PAGE });
    bxDraw();
    bxWrite();
    bxUp();
  }

  // ---- the address
  function bxWrite() {
    alone.address.set(bx.open.length ? bx.open[bx.open.length - 1] : null, { also: bx.open.slice(0, -1).join(".") || null, kind: bx.kind && bx.kind.id, part: bx.part && bx.part.id, size: bx.size && bx.size.toLowerCase(), uses: bx.uses && bx.uses.id, by: bx.by && bx.by.id, from: bx.from ? "contract" : null });
  }
  function bxRead() {                                          // -> the row at its head, or null. What it names and there is not is left out
    const get = (list, key) => (list || []).find((x) => x.id === alone.address.get(key)) || null, size = (alone.address.get("size") || "").toUpperCase();
    const part = alone.address.get("part"), kind = get(DATA.kinds, "kind") || (part && DATA.kinds.find((k) => k.parts.some((p) => p.id === part))) || null;
    Object.assign(bx, { kind: kind, part: get(kind && kind.parts, "part"), size: kind && BX_SHIP.includes(kind.kind) && bxSizes.includes(size) ? size : null, uses: get(DATA.materials, "uses"), by: get(DATA.givers, "by"),
      from: alone.address.get("from") === "contract", q: "", show: BX_PAGE, open: [] });
    const first = alone.address.first;
    if (!bxById.has(first)) return null;
    if (!bxSet().some((x) => x.r.id === first)) Object.assign(bx, { kind: null, part: null, size: null, uses: null, by: null, from: false });      // the row it names is not among what it sets: the row was meant
    const list = bxSet().map((x) => x.r.id);
    bx.open = bxOne((alone.address.get("also") || "").split(".")).filter((id) => id !== first && list.includes(id)).concat(first);
    bx.show = Math.ceil((Math.max(...bx.open.map((id) => list.indexOf(id))) + 1) / BX_PAGE) * BX_PAGE;
    return first;
  }

  // ---- the page stands
  (() => {
    bxU.bar = alone.bar({ pick: "Pick a kind", find: "Find a name or material", query: bxQuery });
    bxU.sets = h("div", "bp-sets");
    bxU.bar.node.insertBefore(bxU.sets, bxU.bar.panel);        // what is set stays in reach on a phone, where the panel is shut
    bxU.picker = bxPicker();
    bxU.bar.panel.appendChild(bxU.picker);
    bxU.title = h("h2", "bp-title", "");
    bxU.say = h("p", "bp-say", "");
    bxU.say.setAttribute("role", "status");
    bxU.head = h("div", "bp-h", bxU.title, bxU.say);
    bxU.from = bxSeg("bp-con", "Who gives it", (v) => bxChange({ from: v }));
    bxU.size = bxSeg("bp-sizes", "Size", (v) => bxChange({ size: v }));
    bxU.switches = h("div", "bp-bar", bxU.from.node, bxU.size.node);
    bxU.lines = h("ul", "bp-hits");
    bxU.foundSay = h("span", "", "");
    bxU.found = h("p", "bp-found", h("span", "cap", "Names"), bxU.foundSay);
    bxU.found.setAttribute("role", "status");
    bxU.cols = h("div", "bp-cols", h("p", "cap", "Blueprint"), h("p", "cap", "Takes"), h("p", "cap", "Who gives it"));
    bxU.list = h("ol", "bp-list");
    bxU.end = h("div", "bp-end");
    bxU.about = h("div", "bp-about frame");
    bxU.main = h("div", "bp-main frame", bxU.switches, bxU.lines, bxU.cols, bxU.found, bxU.list, bxU.end);
    const side = h("div", "bp-side", bxU.bar.node);
    const place = () => {                                      // in landscape the head stands under the picker, else over the list
      if (alone.layout() === "landscape") { bxU.about.appendChild(bxU.head); side.appendChild(bxU.about); } else { bxU.about.remove(); bxU.main.prepend(bxU.head); }
    };
    bxU.page = h("div", "bp", side, bxU.main);
    alone.root.appendChild(bxU.page);
    alone.onLayout(place);
    for (const m of [bxUpright, bxNarrow]) m.addEventListener("change", bxWords);
    place();
    const go = () => { const at = bxRead(); bxDraw(); if (at) alone.top(bxRows.get(at).li); };
    alone.address.on(() => { bxU.bar.text(""); go(); });
    go();
    const y = history.state && history.state.y;                // a reload: as many rows as were seen, before host.js scrolls back
    while (num(y) && y + window.innerHeight > document.documentElement.scrollHeight && bx.show < bxList.length) { bx.show += BX_PAGE; bxDraw(); }
  })();
