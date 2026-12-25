  /* ---- The contracts on a page of their own (tools/pages.py): by its title, what one asks, who is there and what it gives.
     A row is a title from one company. What all contracts behind it share stands on it, what differs in its `ways`
     (tools/alone/contracts.py makes the data and says its rules). Every fact goes through `ctGet` or `ctEvery`, so that one of
     a way is never read as one of the title. While the search holds letters it rules the list; else what is set does. */
  const CT_PAGE = 50, CT_GAP = 6, CT_LINES = 4;                // rows at a time; the most words the game puts into a gap; kinds and blueprints above a search
  const CT_WAYS = 6, CT_JOBS = 8;                              // of an opened row, of the picker: so many at once
  const CT_WHERE = [["stanton", "Stanton"], ["pyro", "Pyro"], ["nyx", "Nyx"]], CT_HOW = [["foot", "On foot"], ["ship", "In a ship"], ["vehicle", "In a vehicle"]];
  const CT_LAW = [["lawful", "Lawful"], ["unlawful", "Unlawful"]];

  // ---- the data, made ready once
  const ctPlain = (s) => s.toLowerCase().normalize("NFKD").replace(/[\u0300-\u036f'\u2018\u2019]/g, "").replace(/[^a-z0-9]+/g, " ").trim();      // letters and figures, one space between two words
  const ctSlug = (s) => s.toLowerCase().replace(/"/g, "").normalize("NFKD").replace(/[^\x00-\x7f]/g, "").replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "");      // the build's own rule for an address
  const ctOne = (list) => Array.from(new Set(list));
  const ctMany = (n, one, many) => n.toLocaleString("en-US") + " " + (n === 1 ? one : many || one + "s");
  const ctWays = (r) => r.ways || [{}];
  const ctGet = (r, w, fact) => (fact in r ? r[fact] : w[fact]);                    // undefined: the files do not say
  const ctEvery = (r, fact) => (fact in r ? [r[fact]] : ctWays(r).filter((w) => fact in w).map((w) => w[fact]));
  const ctNobody = { id: "no-company", name: "No company named", none: true };       // the notes of private people
  const ctById = new Map(DATA.rows.map((r) => [r.id, r]));
  for (const r of DATA.rows) {
    r.who = r.giver === undefined ? ctNobody : DATA.givers[r.giver];
    r.parts = r.title.split(/(\{[^}]*\})/).filter(Boolean);                          // "Chase Down ", "{a name}"
    r.fixed = r.title.split(/\{[^}]*\}/).map((p) => ctPlain(p).split(" ").filter(Boolean));      // the words between the gaps, a list each
    r.words = " " + r.fixed.flat().join(" ");
    r.size = r.fixed.flat().join("").length;
    r.names = new Set(ctEvery(r, "blueprints").flatMap((v) => v.flatMap((e) => DATA.lists[e[0]].names)));
    const steps = ctEvery(r, "step");
    r.low = steps.length ? Math.min(...steps) : Infinity;
  }
  const ctByRank = DATA.rows.map((r, i) => ({ r: r, i: i })).sort((a, b) => (a.r.giver === undefined ? 1e9 : a.r.giver) - (b.r.giver === undefined ? 1e9 : b.r.giver) || (a.r.low === b.r.low ? 0 : a.r.low < b.r.low ? -1 : 1) || a.i - b.i).map((x) => x.r);      // company, lowest rank, title
  {
    const mine = DATA.rows.filter((r) => r.who.none);
    Object.assign(ctNobody, { n: mine.length, bp: mine.filter((r) => r.names.size).length, in: ctOne(mine.flatMap((r) => ctEvery(r, "in").flat())).sort(), kinds: DATA.kinds.filter((k) => mine.some((r) => ctEvery(r, "kind").includes(k.kind))).map((k) => k.name) });
  }
  const ctGivers = DATA.givers.concat(ctNobody.n ? [ctNobody] : []);
  // a blueprint as /blueprints has it: one row with every finish, and each finish by its own name. The row's name is the one its
  // address was made of: a finish's words are taken out of the middle or the end
  const ctPrints = (() => {
    const by = new Map();
    DATA.names.forEach(([name, id], i) => { const key = id || ctSlug(name); if (!by.has(key)) by.set(key, { id: key, of: new Set(), all: [] }); by.get(key).of.add(i); by.get(key).all.push(name); });
    const short = (id, name) => {
      const w = name.split(" ");
      for (let cut = 0; cut < w.length; cut++) for (let i = 1; i + cut <= w.length; i++) { const t = w.slice(0, i).concat(w.slice(i + cut)).join(" "); if (ctSlug(t) === id) return t; }
      return null;
    };
    for (const p of by.values()) {
      p.name = p.all.map((n) => short(p.id, n)).find(Boolean) || p.all.slice().sort((a, b) => a.length - b.length)[0];
      p.one = p.of.size > 1 ? Array.from(p.of, (i) => ({ id: ctSlug(DATA.names[i][0]), of: new Set([i]), name: DATA.names[i][0], row: p, one: [] })).filter((x) => !by.has(x.id)) : [];
    }
    for (const p of Array.from(by.values())) for (const x of p.one) by.set(x.id, x);
    for (const p of by.values()) {
      p.words = " " + ctPlain(p.name);
      p.tight = ctPlain(p.name).replace(/ /g, "");                                   // "p6lr" finds the P6-LR
      p.n = DATA.rows.filter((r) => Array.from(p.of).some((i) => r.names.has(i))).length;
    }
    return by;
  })();

  // ---- what is set. A title stays when ONE of its ways, with what stands on the row, meets all of it: a title that gives a
  // blueprint in Nyx alone is no answer to "Pyro" and "gives a blueprint". `null`: the files do not say
  const ct = { kind: null, job: null, where: null, how: null, law: null, gives: null, by: null, q: "", show: CT_PAGE,       // `kind`, `job`, `by` and a `gives` that is not "any": the data's own objects
               open: [], only: [], all: new Set(), jobs: false, prints: false, moved: false };      // `open`: the rows that stand open, the last one opened last; `only`: with nothing set, the rows an address named; `all`: those that show every way
  const CT_ASKS = {
    kind: (s, r, w) => ctGet(r, w, "kind") === s.kind.kind && (!s.job || ctGet(r, w, "job") === s.job.name),
    where: (s, r, w) => { const v = ctGet(r, w, "in"); return v === undefined ? null : v.includes(s.where); },
    how: (s, r, w) => { const v = ctGet(r, w, "how"); return v === undefined ? null : v === s.how; },
    law: (s, r, w) => { const v = ctGet(r, w, "law"); return v === undefined ? null : v === s.law; },
    gives: (s, r, w) => { const v = ctGet(r, w, "blueprints") || []; return s.gives === "any" ? v.length > 0 : v.some((e) => DATA.lists[e[0]].names.some((i) => s.gives.of.has(i))); },
  };
  function ctFits(s, r, w) {                                   // true, false, or null: nothing speaks against it, but the files do not say all that is asked
    let sure = true;
    for (const k in CT_ASKS) { if (!s[k]) continue; const v = CT_ASKS[k](s, r, w); if (v === false) return false; if (v === null) sure = null; }
    return sure;
  }
  const ctStays = (s, r) => (!s.by || r.who === s.by) && ctWays(r).some((w) => ctFits(s, r, w) === true);
  const ctUnsaid = (k) => DATA.rows.filter((r) => !ctStays(ct, r) && ctStays({ ...ct, [k]: null }, r) && ctWays(r).some((w) => CT_ASKS[k](ct, r, w) === null && ctFits({ ...ct, [k]: null }, r, w) === true)).length;      // titles that fit but for this one thing, which their files do not say
  const ctLeft = (more) => { const s = { ...ct, ...more }; return DATA.rows.reduce((n, r) => n + ctStays(s, r), 0); };      // how many titles there would be with this set too: the number beside a choice
  const ctIsSet = () => !!(ct.kind || ct.where || ct.how || ct.law || ct.gives || ct.by);

  // ---- the search, through all titles whatever is set. 1: the typed words are the title, one to six in each gap; 2: its beginning,
  // with one fixed piece whole; 3: they stand in it one after the other; 4: each begins a word of it; 5: letters inside a word, when
  // no title is typed whole. A company, a place, a kind of job and a blueprint are lines of their own (ctLines)
  function ctFill(q, fixed) {                                  // 2: the words of `q` fill the title to its end; 1: they begin such a filling, a fixed piece whole; 0: neither
    let best = 0;
    const last = fixed.length - 1, go = (i, at, whole) => {    // piece i must stand at word `at`; after it comes a gap, or the end
      const p = fixed[i], left = q.length - at;
      for (let k = 0; k < Math.min(p.length, left); k++) if (p[k] !== q[at + k] && !(k === left - 1 && whole && p[k].startsWith(q[at + k]))) return;
      if (left < p.length || (p.length && left === p.length && p[left - 1] !== q[at + left - 1])) { if (whole) best = Math.max(best, 1); return; }
      at += p.length;
      whole = whole || p.length > 0;
      if (i === last) { if (at === q.length) best = 2; return; }
      if (whole && q.length - at <= CT_GAP) best = Math.max(best, 1);
      for (let g = 1; g <= CT_GAP && at + g <= q.length && best < 2; g++) go(i + 1, at + g, whole);
    };
    go(0, 0, false);
    return best;
  }
  const ctHas = (words, q) => q.every((x) => words.includes(" " + x));
  function ctFind(text) {
    const said = ctPlain(text), q = said.split(" ").filter(Boolean), out = [];
    if (!q.length) return out;
    for (const r of DATA.rows) {
      const f = ctFill(q, r.fixed), at = f === 2 ? 1 : f === 1 || r.words.startsWith(" " + said) ? 2 : r.words.includes(" " + said) ? 3 : ctHas(r.words, q) ? 4 : said.length > 2 && r.words.includes(said) ? 5 : 0;
      if (at) out.push({ r: r, at: at });
    }
    if (out.some((x) => x.at === 1)) for (let i = out.length - 1; i >= 0; i--) if (out[i].at === 5) out.splice(i, 1);
    const who = (r) => (r.who.none ? "\uffff" : r.who.name);
    return out.sort((a, b) => a.at - b.at || b.r.size - a.r.size || (who(a.r) < who(b.r) ? -1 : who(a.r) > who(b.r) ? 1 : 0)).map((x) => x.r);      // among equals as the data stands: by title
  }
  function ctLines(text) {                                     // -> { all: the lines above the titles, each to press, rest: how many blueprints more }: a name whose words the letters begin
    const said = ctPlain(text), q = said.split(" ").filter(Boolean), tight = said.replace(/ /g, "");
    if (said.length < 2) return { all: [], rest: 0 };
    const fits = (name) => ctHas(" " + ctPlain(name), q), first = (x) => (ctPlain(x.name).startsWith(said) ? 0 : 1);
    const load = (x) => (/ (?:magazine|battery)\b/i.test(x.name) ? 1 : 0);            // a gun before what it is loaded with
    const better = (a, b) => first(a) - first(b) || load(a) - load(b) || b.n - a.n || (a.name < b.name ? -1 : 1), has = (p) => ctHas(p.words, q) || (tight.length > 2 && p.tight.startsWith(tight));
    const kinds = DATA.kinds.flatMap((k) => [{ set: { kind: k, job: null }, name: k.name, say: ctMany(k.n, "title") }].concat(k.jobs.map((j) => ({ set: { kind: k, job: j }, name: j.name, say: k.name + ", " + ctMany(j.n, "title") })))).filter((x) => fits(x.name));
    const prints = Array.from(ctPrints.values()).filter((p) => (p.all ? has(p) : has(p) && !has(p.row))).sort(better), n = ct.prints ? prints.length : CT_LINES;      // a finish by itself only when its own words were typed
    const all = DATA.givers.filter((g) => fits(g.name)).sort(better).map((g) => ({ set: { by: g }, name: g.name, mark: "doc", say: ctMany(g.n, "title") }))
      .concat(CT_WHERE.map((x) => x[1]).filter(fits).map((w) => ({ set: { where: w }, name: w, mark: "pin", say: ctMany(DATA.rows.filter((r) => ctEvery(r, "in").some((v) => v.includes(w))).length, "title") })), kinds.slice(0, CT_LINES),
        prints.slice(0, n).map((p) => ({ set: { gives: p }, name: p.name, mark: "bp", say: ctMany(p.n, "title gives it", "titles give it") })));
    return { all: all, rest: Math.max(0, prints.length - n) };
  }
  const ctFront = () => !ct.q && !ctIsSet();                   // nothing typed and nothing set: the companies

  // ---- the address: #<the row opened last>&also=<the other open ones>&by=&gives=&kind=&job=&in=&how=&law=. A part not known is
  // passed over; the search does not stand in it
  const ctKey = (pairs, word) => { const p = pairs.find((x) => x[1] === word); return p ? p[0] : null; };
  const ctWord = (pairs, key) => { const p = pairs.find((x) => x[0] === key); return p ? p[1] : null; };
  function ctKeep() {
    const open = ct.open.map((r) => r.id);
    alone.address.set(open.length ? open[open.length - 1] : null, { also: open.slice(0, -1).join(".") || null,
      by: ct.by && ct.by.id, gives: ct.gives === "any" ? "any" : ct.gives && ct.gives.id, kind: ct.kind && ct.kind.id, job: ct.job && ct.job.id,
      in: ctKey(CT_WHERE, ct.where), how: ctKey(CT_HOW, ct.how), law: ctKey(CT_LAW, ct.law),
    });
  }
  function ctRead() {
    const get = alone.address.get, job = get("job"), gives = get("gives"), has = (k) => k.jobs.find((j) => j.id === job);
    const row = ctById.get(alone.address.first), also = (get("also") || "").split(".").map((id) => ctById.get(id)).filter((r) => r && r !== row);
    ct.by = ctGivers.find((g) => g.id === get("by")) || null;
    ct.gives = gives === "any" ? "any" : ctPrints.get(gives) || null;
    ct.kind = DATA.kinds.find((k) => k.id === get("kind")) || (get("kind") === null && DATA.kinds.filter(has).sort((a, b) => has(b).n - has(a).n)[0]) || null;      // a job alone: the kind most of its titles are of
    ct.job = (ct.kind && has(ct.kind)) || null;
    ct.where = ctWord(CT_WHERE, get("in"));
    ct.how = ctWord(CT_HOW, get("how"));
    ct.law = ctWord(CT_LAW, get("law"));
    Object.assign(ct, { q: "", show: CT_PAGE, open: [], only: [], jobs: false, prints: false });
    ct.all.clear();
    if (!row) return;
    if (!ctStays(ct, row)) Object.assign(ct, { kind: null, job: null, where: null, how: null, law: null, gives: null, by: null });      // the row it names is not among what it sets: the row was meant
    ct.open = ctOne(also).filter((r) => ctStays(ct, r)).concat(row);
    if (!ctIsSet()) { ct.only = ct.open.slice().reverse(); return; }
    const list = ctByRank.filter((r) => ctStays(ct, r));
    ct.show = Math.ceil((Math.max(...ct.open.map((r) => list.indexOf(r))) + 1) / CT_PAGE) * CT_PAGE;
  }

  const ctButton = (cls, press, ...kids) => { const b = h("button", cls, ...kids); b.type = "button"; b.addEventListener("click", () => guarded("contracts", press)); return b; };

  // ---- the drawing of one title and of one company: words from the data, and what is set where that stands first. It changes nothing
  const ctLook = (() => {
    const uniq = ctOne, J = JSON.stringify, low = (s) => s[0].toLowerCase() + s.slice(1), n1 = (n) => n.toLocaleString("en-US");
    const list = (a, w) => (a.length < 2 ? a.join("") : a.slice(0, -1).join(", ") + " " + w + " " + a[a.length - 1]);
    const or = (v, f) => list(uniq(v.map((x) => (f ? f(x) : x))), "or"), ors = (v) => list(uniq(v).map((x, i) => (i ? low(x) : x)), "or");
    const mine = () => (!ct.q && ct.gives && ct.gives !== "any" ? ct.gives : null);  // the blueprint that is set: its name stands first and is marked
    const names = (e) => DATA.lists[e[0]].names, sizeOf = (e) => DATA.lists[e[0]].of, name = (i) => DATA.names[i][0];
    const to = (i) => { const id = DATA.names[i][1]; return id && alone.page ? alone.page("blueprints", "#" + id) : null; };      // null: plain words

    // ---- a row, closed
    const title = (r) => r.parts.map((p) => (p[0] === "{" ? h("i", "ct-gap", p.slice(1, -1)) : p));
    function seven(at) {                                       // a scale of seven over several ways: full to the lowest, half to the highest
      const a = Math.min(...at), z = Math.max(...at), m = h("span", "ct-7" + (z === 7 ? " is-top" : ""));
      m.setAttribute("aria-hidden", "true");
      for (let i = 1; i <= 7; i++) m.append(h("i", i <= a ? "is-on" : i <= z ? "is-half" : ""));
      return m;
    }
    const tag = (cls, mark, ...kids) => h("span", "ct-tag " + cls, icon(mark), h("span", "", ...kids));
    function ranks(r) {                                        // "Contractor or higher", the same in all; else the lowest of them "and up"
      const s = ctWays(r).map((w) => [ctGet(r, w, "step"), ctGet(r, w, "rank")]).filter((x) => x[1]).sort((a, b) => a[0] - b[0]), all = uniq(s.map((x) => x[1]));
      return !all.length ? null : all.length === 1 ? all[0] : all[0].replace(/ (or higher|only|to .*)$/, "") + " and up";
    }
    function tells(r) {                                        // what must be seen before it is opened
      const ws = ctWays(r), all = ws.length, out = [], some = (n) => (n === all ? "" : " in " + n + " of " + all + " ways");
      const un = ws.filter((w) => ctGet(r, w, "law") === "Unlawful").length, crew = ws.filter((w) => ctGet(r, w, "alone") === false).length, lists = ws.map((w) => ctGet(r, w, "blueprints")).filter(Boolean);
      if (un) out.push(tag("is-un", "warn", "Unlawful" + some(un)));
      if (crew) out.push(tag("is-crew", "crew", "Not for one player" + some(crew)));
      if (lists.length) {
        const ns = uniq(lists.flat().flatMap(names)), me = mine() && ns.some((i) => mine().of.has(i)) ? mine().name : null, of = uniq(lists.map((v) => sizeOf(v[0]))), one = uniq(lists.map(J)).length === 1 && lists[0].length === 1;
        out.push(tag("is-bp", "bp", me ? h("b", "", me) : ns.length === 1 ? "Blueprint: " + name(ns[0]) : "Blueprint",
          one && lists[0][0][1] < 1 ? ", 1 time in " + Math.round(1 / lists[0][0][1]) : lists.length < all ? some(lists.length) : (me || ns.length > 1) && of.length === 1 && of[0] > 1 && lists[0].length === 1 ? ", one of " + of[0] : ""));
      }
      return out;
    }
    function row(r) {
      const open = ct.open.includes(r), risk = uniq(ctEvery(r, "risk").map((x) => x.at)).sort((a, b) => a - b), ins = CT_WHERE.map((x) => x[1]).filter((s) => ctEvery(r, "in").some((v) => v.includes(s))), rank = ranks(r), n = ctWays(r).length, said = tells(r), jobs = uniq(ctEvery(r, "job"));
      const b = ctButton("ct-row__b", () => ctTurn(r),
        h("span", "ct-id", h("span", "ct-n", title(r)), ct.by && !ct.q ? null : h("span", "ct-g", r.who.name),
          h("span", "ct-w", [jobs.length > 2 ? jobs.length + " jobs" : ors(jobs), ors(ctEvery(r, "how")), n > 1 ? n + " ways" : null].filter(Boolean).map((x) => h("span", "", x)))),
        h("span", "ct-at", ins.length ? h("span", "ct-in", icon("pin"), ins.join(", ")) : null, rank ? h("span", "ct-rank", rank) : null),
        h("span", "ct-more", risk.length ? h("span", "ct-risk", seven(risk), h("span", "", "Risk ", h("b", "", risk.length > 1 ? risk[0] + " to " + risk[risk.length - 1] : String(risk[0])), " of 7")) : null, said.length ? h("span", "ct-tags", said) : null),
        icon("down", "ct-v"));
      const li = h("li", "ct-row" + (open ? " is-open" : ""), b, open ? opened(r) : null);
      b.setAttribute("aria-expanded", String(open));
      li.dataset.id = r.id;
      return li;
    }

    // ---- the ways: those that differ in one thing alone stand in one block. Every pairing of what a block says is offered: nothing
    // is lost by it. A way that does not say a thing never joins one that does. What is then the same in all goes up to the row
    const JOIN = ["places", "rep", "guild_rep", "risk", "skill", "mental", "class", "job", "waves", "buy_in"];
    function blocks(r) {
      const system = (w) => ("places" in r || "places" in w ? undefined : ctGet(r, w, "in"));      // of a way that names no place
      const keys = uniq(r.ways.flatMap((w) => Object.keys(w))).filter((k) => k !== "in" && k !== "step").concat(r.ways.some(system) ? ["system"] : []), said = (x, k) => J(x.v[k].map(J).sort());
      let g = r.ways.map((w) => ({ of: [w], v: Object.fromEntries(keys.map((k) => { const v = k === "system" ? system(w) : w[k]; return [k, [v === undefined ? null : v]]; })) }));
      for (let again = true; again;) {
        again = false;
        for (const k of JOIN.filter((x) => keys.includes(x))) {
          const m = new Map();
          for (const x of g) { const id = J(keys.map((y) => (y === k ? x.v[k][0] === null : said(x, y)))); if (m.has(id)) m.get(id).push(x); else m.set(id, [x]); }
          if (m.size === g.length) continue;
          again = true;
          g = Array.from(m.values(), (v) => v.reduce((a, y) => ({ of: a.of.concat(y.of), v: { ...a.v, [k]: a.v[k].concat(y.v[k].filter((z) => !a.v[k].some((q) => J(q) === J(z)))) } })));
        }
      }
      const same = keys.filter((k) => g.every((x) => said(x, k) === said(g[0], k))), up = {};
      for (const k of same) if (g[0].v[k][0] !== null) up[k] = g[0].v[k];
      return { g: g.length > 1 ? g : [], keys: keys.filter((k) => !same.includes(k)), up: up };
    }

    // ---- words
    const line = (dt, ...dd) => { const k = dd.flat(9).filter(Boolean); return k.length ? h("div", "ct-l", h("dt", "", dt), k.map((x) => h("dd", "", x))) : null; };
    const guild = (x) => x.replace(/ \(([\d,]+)\)$/, ", from $1 standing");         // where that rank of the guild begins
    const place = (p) => { const [a, b] = p.split(/: (.*)/); return b ? [h("b", "", a), h("span", "ct-of", b)] : [h("b", "", a)]; };
    const places = (v) => { const p = uniq(v.flat()), short = p.filter((x) => !x.includes(": ")); return (short.length ? [h("b", "", list(short, "and"))] : []).concat(p.filter((x) => x.includes(": ")).map(place)); };
    const plus = (v) => or(v, (x) => "+" + n1(x)) + " standing";
    const SCALES = [["Risk", "risk"], ["Skill", "skill"], ["Focus", "mental"]], steps = (v) => list(uniq(v.map((x) => x.at)).sort((a, b) => a - b).map(String), "or");
    const scale = (word, v) => h("li", "ct-scale", h("b", "", word), seven(v.map((x) => x.at)), h("span", "", h("b", "", steps(v)), " of 7"), h("span", "ct-says", v.slice().sort((a, b) => a.at - b.at).map((x) => h("span", "", (v.length > 1 ? x.at + ": " : "") + x.says))));
    const MANY = { Criminal: "Criminals", "Pyro Outlaw": "Pyro outlaws" }, crowd = (a) => list(a.map((x) => MANY[x] || x), "and");      // the record's word for a kind of people, in the plural
    function people(v) {                                       // `sides`: a group without a role is never called hostile
      const p = v.people, some = (a) => (a.includes("?") ? "who: ?" : crowd(a));
      return [v.fight ? line("You fight", some(v.fight) + (v.ships ? ", ships of class " + v.ships : "")) : null,
        p ? line("On the ground", (p.most ? "up to " + ctMany(p.most, "person", "people") : "how many: ?") + (p.who && p.who.length ? ": " + crowd(p.who) : "")) : null,
        v.guard ? line("You guard", some(v.guard)) : null,
        v.also ? line("Also there", v.also.includes("?") ? "Others. The files do not say who, or if they are hostile." : crowd(v.also) + ". The files do not say if they are hostile.") : null];
    }
    const mind = (spare, own) => (spare || own ? h("div", "ct-mind", icon("hand"), h("p", "", spare ? h("b", "", "Do not harm " + list(spare, "or") + ".") : null, spare && own ? " " : null, own ? "People at the site are not hostile by default." : null)) : null);
    const notAlone = () => h("p", "ct-no", icon("crew"), h("b", "", "Not for one player"));

    // ---- blueprints
    function print(i) {
      const go = to(i), x = h(go ? "a" : "span", go ? "ct-bp__a" : "ct-bp__n", name(i));
      if (go) x.href = go;
      return h("li", "ct-bp" + (mine() && mine().of.has(i) ? " is-hit" : ""), x);
    }
    const order = (e) => { const me = mine(), all = names(e); return me ? all.filter((i) => me.of.has(i)).concat(all.filter((i) => !me.of.has(i))) : all; };
    const rule = (e) => { const of = sizeOf(e), c = e[1] < 1 ? "1 time in " + Math.round(1 / e[1]) + ", " : ""; return of === 1 ? (c ? c + "this one" : "Gives this one") : (c ? c + "one of these " : "Gives one of these ") + of; };
    const listed = (e) => { const rest = sizeOf(e) - names(e).length; return h("ul", "ct-bps", order(e).map(print), rest > 0 ? h("li", "ct-bp ct-bp--rest", "and " + rest + " more, not named in the files") : null); };
    const prints = (v) => (v.length > 1 && v.every((e) => sizeOf(e) === 1 && e[1] === 1) ? [h("p", "ct-rule", "Gives all " + v.length + " of these"), h("ul", "ct-bps", v.flatMap(names).map(print))] : v.flatMap((e) => [h("p", "ct-rule", rule(e)), listed(e)]));
    function wayPrints(v) {                                    // in a way: one is said at once; a list is a line to press, with its first names under it
      if (v.every((e) => sizeOf(e) === 1 && names(e).length)) return h("div", "ct-wb", v.flatMap(names).map((i) => {
        const go = to(i), x = h(go ? "a" : "p", "ct-bp__a" + (go ? "" : " is-word"), icon("bp", "ct-ic"), h("span", "", "Gives ", h("b", "", name(i))));
        if (go) x.href = go;
        return h("div", "ct-wb1" + (mine() && mine().of.has(i) ? " is-hit" : ""), x);
      }));
      return h("div", "ct-wb", v.map((e) => {
        const peek = h("p", "ct-peek", order(e).map(name).join(", ")), all = h("div", "ct-wb__l");
        const b = ctButton("ct-wb__b", () => put(!b.classList.contains("is-on")), icon("bp", "ct-ic"), h("span", "", rule(e)), icon("down", "ct-wb__v"));
        const put = (on) => { b.classList.toggle("is-on", on); b.setAttribute("aria-expanded", String(on)); show(peek, !on); all.replaceChildren(...(on ? [listed(e)] : [])); };
        put(!!mine() && names(e).some((i) => mine().of.has(i)));
        return h("div", "ct-wb1", b, peek, all);
      }));
    }

    // ---- a row, opened: what holds for all its ways, and then what differs
    const part = (cls, cap, note, ...kids) => { const k = kids.flat(9).filter(Boolean); return k.length ? h("section", "ct-s " + cls, h("div", "ct-s__h", h("h3", "cap", cap), note ? h("span", "ct-s__n", note) : null), k) : null; };
    const facts = (...k) => { const l = k.flat(9).filter(Boolean); return l.length ? h("dl", "ct-dl", l) : null; };
    function opened(r) {
      const B = r.ways ? blocks(r) : { g: [], keys: [], up: {} }, has = (k) => (k in B.up ? B.up[k] : k in r ? [r[k]] : null), one = (k) => { const v = has(k); return v && v[0]; }, by = r.who.none ? "" : " with " + r.who.name, g = r.goods;
      const scales = SCALES.filter((s) => has(s[1])).map(([word, k]) => scale(word, has(k)));
      const left = h("div", "ct-c",
        mind(one("spare"), one("own")),
        part("ct-alone", "How hard", scales.length ? "as the game\u2019s makers rate it" : null, one("alone") === false ? notAlone() : null, scales.length ? h("ul", "ct-scales", scales) : null, facts(has("class") ? line("Class", or(has("class"))) : null)),
        part("ct-who", "Who is there", null, facts(one("sides") ? people(one("sides")) : null, has("waves") ? line("It comes in", or(has("waves"), (x) => ctMany(x, "wave"))) : null)),
        part("ct-asks", "What it asks and gives", null, facts(
          line("You need", has("rank") ? or(has("rank")) + by : null, has("guild_rank") ? or(has("guild_rank"), guild) : null, has("crime") ? "a CrimeStat of " + one("crime") : null),
          line("It gives", has("rep") ? plus(has("rep")) + by : null, has("guild_rep") ? or(has("guild_rep")) : null, r.pay ? uniq(r.pay.map(n1)).join(" to ") + " aUEC" : null),
          line("It costs", has("buy_in") ? or(has("buy_in"), n1) + " aUEC to take it" : null),
          has("law") ? line("The law", one("law")) : null)));
      const right = h("div", "ct-c",
        has("blueprints") ? part("ct-gives", "Blueprints", null, prints(one("blueprints"))) : null,
        part("ct-place", "Where", null, facts(has("places") ? line("Offered in", places(has("places")).map((x) => h("span", "", x))) : has("in") && !["places", "system"].some((k) => B.keys.includes(k)) ? line("System", h("b", "", one("in").join(", "))) : null,      // the record names the system alone: that says not where it is offered
          has("job_in") ? line("The job is in", h("b", "", one("job_in"))) : null, has("taken") ? line("Taken at", one("taken")) : null, has("site") ? line("The site", one("site")) : null)),
        part("ct-about2", "What it is about", null, facts(
          g ? line(r.kind === "cargo" ? "Cargo" : "Goods", g.what, g.more ? "and " + g.more + " more" : null) : null,
          g && g.box ? line("Largest box", g.box + " SCU") : null,
          line("Good to know", has("limit") ? "There is a time limit." : null, has("part") ? "Part of the cargo still pays." : null))));
      const halves = [left, right].filter((c) => c.childNodes.length), all = B.g.length ? ways(r, B) : null;
      if (!halves.length && !all) return h("div", "ct-open", h("p", "ct-bare", "The game\u2019s files say no more about this one."));
      return h("div", "ct-open" + (halves.length < 2 ? " is-one" : ""), halves, all);
    }

    // ---- one block a way, with what differs and nothing else, in the same order in each. First what tells it apart
    const LEAD = { places: "Place", system: "System", job: "Job", how: "How", class: "Class", rank: "Rank", guild_rank: "Guild rank", law: "The law", sides: "Who is there", rep: "Standing", risk: "Risk", skill: "Skill", mental: "Focus", site: "The site", taken: "Taken at" };
    function ways(r, B) {
      const lead = Object.keys(LEAD).find((k) => B.keys.includes(k)), known = (x, k) => x.v[k].filter((y) => y !== null), max = ct.all.has(r) ? B.g.length : CT_WAYS;
      function head(x) {
        const v = lead ? known(x, lead) : [], none = h("b", "", LEAD[lead] + ": ?");
        if (!lead) return h("b", "", "Way " + (B.g.indexOf(x) + 1));                  // they differ in what they give alone
        if (lead === "taken") return h("b", "", v[0] || "The mobiGlas");
        if (!v.length && (lead === "places" || lead === "system")) { const s = lead === "places" && B.keys.includes("system") && known(x, "system")[0]; return h("b", "", s ? "System: " + s.join(", ") : "Place: ?"); }
        if (!v.length) return lead === "guild_rank" ? h("b", "", "No guild rank asked") : none;
        if (lead === "system") return h("b", "", "System: " + v[0].join(", "));
        if (lead === "places") return places(v).map((p) => h("span", "ct-way__p", p));
        if (lead === "risk" || lead === "skill" || lead === "mental") return h("b", "", LEAD[lead] + " " + steps(v) + " of 7");
        if (lead === "sides") { const s = v[0]; return h("b", "", list([s.fight && "You fight " + crowd(s.fight), s.people && "people on the ground", s.guard && "you guard " + crowd(s.guard), s.also && "also there: " + crowd(s.also)].filter(Boolean), "and").replace(/^./, (c) => c.toUpperCase())); }
        if (lead === "rep") return h("b", "", plus(v));
        return h("b", "", ors(lead === "guild_rank" ? v.map(guild) : v));
      }
      function block(x) {
        const d = (k) => B.keys.includes(k) && k !== lead, v = (k) => (B.keys.includes(k) ? known(x, k) : []), say = (k, word, f) => (d(k) ? line(word, v(k).length ? f(v(k)) : "?") : null), sides = v("sides")[0], bl = v("blueprints")[0];
        const rated = SCALES.filter((s) => d(s[1])).map(([word, k]) => h("span", "ct-mini", word + " ", h("b", "", v(k).length ? steps(v(k)) : "?")));
        const li = h("li", "ct-way", h("div", "ct-way__h", h("h4", "", head(x)), x.of.length > 1 ? h("span", "ct-way__n", x.of.length + " ways") : null),
          v("alone")[0] === false ? notAlone() : null,
          mind(v("spare")[0], v("own")[0]),
          facts(say("job", "Job", ors), say("kind", "Kind", (a) => or(a, (k) => DATA.kinds.find((y) => y.kind === k).name)), say("how", "How", ors), say("class", "Class", or),
            rated.length ? line("Rated", h("span", "ct-minis", rated, h("span", "", "of 7"))) : null,
            line("You need", d("rank") ? (v("rank").length ? or(v("rank")) : "rank: ?") : null, d("guild_rank") && v("guild_rank").length ? or(v("guild_rank"), guild) : null, v("crime").length ? "a CrimeStat of " + v("crime")[0] : null),
            line("It gives", d("rep") ? (v("rep").length ? plus(v("rep")) : "standing: ?") : null, v("guild_rep").length ? or(v("guild_rep")) : null),
            d("buy_in") ? line("It costs", v("buy_in").length ? or(v("buy_in"), n1) + " aUEC to take it" : "no buy-in in the files") : null,
            v("job_in").length ? line("The job is in", v("job_in")[0]) : null,
            d("taken") ? line("Taken at", v("taken")[0] || "the mobiGlas") : null,
            sides ? people(sides) : d("sides") ? line("Who is there", "?") : null,
            v("waves").length ? line("It comes in", or(v("waves"), (y) => ctMany(y, "wave"))) : null,
            say("site", "The site", or), say("law", "The law", or),
            v("limit").length ? line("Good to know", "There is a time limit.") : null, v("part").length ? line("Good to know", "Part of the cargo still pays.") : null),
          B.keys.includes("blueprints") ? (bl ? wayPrints(bl) : h("p", "ct-nobp", icon("bp"), "No blueprint")) : null);
        li.dataset.ways = x.of.map((w) => r.ways.indexOf(w)).join(" ");               // which of the data's ways it says: the test counts them
        return li;
      }
      const fits = (x) => x.of.some((w) => ctFits(ct, r, w) === true), some = !ct.q && ctIsSet() && B.g.some(fits) && !B.g.every(fits), first = some ? B.g.filter(fits) : B.g, rest = some ? B.g.filter((x) => !fits(x)) : [];
      const now = first.slice(0, max), then = rest.slice(0, Math.max(0, max - now.length));
      const set = [ct.where && "in " + ct.where, ct.gives && (ct.gives === "any" ? "a blueprint" : ct.gives.name), ct.job ? low(ct.job.name) : ct.kind && low(ct.kind.name), ct.how && low(ct.how), ct.law && low(ct.law)].filter(Boolean);
      return part("ct-ways", "Offered " + r.ways.length + " ways", "only what differs", some ? h("p", "ct-part", "Fits what is set: " + set.join(", ")) : null, h("ol", "ct-ways__l", now.map(block)),
        then.length ? [h("p", "ct-part", "The other ways"), h("ol", "ct-ways__l is-rest", then.map(block))] : null,
        B.g.length > max ? ctButton("pbtn pbtn--quiet ct-more1", () => { ct.all.add(r); ctAgain(r); }, icon("down"), "Show all " + B.g.length) : null);
    }

    // ---- a company on the first screen
    function company(g) {
      const law = g.law === "Unlawful" ? tag("is-un", "warn", "Unlawful") : g.none ? "Private people" : g.law, ins = (g.in || []).join(", ");
      const b = ctButton("ct-co", () => ctPick({ by: g }), h("span", "ct-co__n", g.name),
        h("span", "ct-co__1", h("span", "ct-co__l", law), h("span", "ct-co__i", ins)), h("span", "ct-co__2", h("span", "ct-co__c", ctMany(g.n, "title")), h("span", "ct-co__b", g.bp ? tag("is-bp", "bp", h("b", "", n1(g.bp)), g.bp === 1 ? " gives a blueprint" : " give a blueprint") : null)),
        h("span", "ct-co__k", g.kinds.join(", ")), icon("down", "ct-go"));
      return h("li", "ct-co1" + (g.none ? " is-none" : "") + (!law && !ins ? " is-few" : ""), b);
    }
    return { row: row, company: company, blocks: blocks };
  })();

  // ---- the page: what is picked and what is set (at the left in landscape), the head, where, the list
  const ctU = { rows: new Map() };                             // its nodes; `rows`: a title -> its node in the list
  let ctList = [];                                             // the titles of the list, the ones under "Show 50 more" too
  const ctCount = (n) => h("small", "", n.toLocaleString("en-US"));

  // What can be picked: a line a question. The figure is what would be left with it and all else that is set; at 0 it is quiet.
  // On a phone it stays open while things are picked, for there are up to five of them, and "Show 38 titles" closes it
  function ctPicker() {
    const held = ctBar.panel.contains(document.activeElement) ? document.activeElement.dataset.k : null;
    const press = (cls, name, n, on, to) => {
      const b = ctButton("ct-k" + cls + (on ? " is-on" : ""), () => ctPick(on && ct.q ? {} : to, true), name, ctCount(n));      // while letters rule the list, what is set comes back with a press
      b.dataset.k = JSON.stringify(Object.keys(to)) + name;
      b.setAttribute("aria-pressed", String(on));
      b.disabled = !n && !on;
      return b;
    };
    const group = (cap, cls, ...kids) => { const g = h("div", "ct-f" + cls, h("p", "cap", cap), h("div", "ct-f__k", ...kids)); g.setAttribute("role", "group"); g.setAttribute("aria-label", cap); return g; };
    const words = (key, pairs) => pairs.map((p) => press("", p[1], ctLeft({ [key]: p[1] }), ct[key] === p[1], { [key]: ct[key] === p[1] ? null : p[1] }));
    const jobs = ct.kind ? ct.kind.jobs.map((j) => ({ j: j, n: ctLeft({ job: j }) })).sort((a, b) => b.n - a.n) : [], cut = jobs.length > CT_JOBS + 1 && !ct.jobs;
    const seen = cut ? jobs.filter((x, i) => (i < CT_JOBS && x.n) || x.j === ct.job) : jobs;
    ctBar.panel.replaceChildren(
      group("Kind", " ct-f--kind", press(" ct-k--whole", "All", ctLeft({ kind: null, job: null }), !ct.kind, { kind: null, job: null }),
        DATA.kinds.map((k) => press(" ct-k--whole", k.name, ctLeft({ kind: k, job: null }), ct.kind === k, { kind: ct.kind === k && !ct.job ? null : k, job: null }))),
      ...(ct.kind ? [group("Job", " ct-f--job", seen.map((x) => press("", x.j.name, x.n, ct.job === x.j, { job: ct.job === x.j ? null : x.j })),
        cut ? ctButton("ct-k ct-k--more", () => { ct.jobs = true; ctPicker(); }, icon("down"), jobs.length - seen.length + " more jobs") : null)] : []),
      group("How", "", words("how", CT_HOW)), group("Law", "", words("law", CT_LAW)),
      group("Gives", "", press("", "A blueprint", ctLeft({ gives: "any" }), ct.gives === "any", { gives: ct.gives === "any" ? null : "any" })), ctU.done);
    if (held) for (const b of ctBar.panel.querySelectorAll("button")) if (b.dataset.k === held) { b.focus({ preventScroll: true }); break; }
  }
  // what is set: a press takes it off. On a monitor the picker stands open beside it and says the kind, how and law itself (contracts.css)
  function ctSets() {
    const off = (on, to, name, mark) => {
      if (!on) return null;
      const b = ctButton("ct-set" + (mark ? "" : " ct-set--pick"), () => ctPick(to), mark ? icon(mark, "ct-ic") : null, h("span", "ct-set__n", name), icon("x"));
      b.setAttribute("aria-label", "Take off " + name);
      return b;
    };
    const p = ct.gives !== "any" && ct.gives;
    ctU.sets.replaceChildren(...[off(ct.by, { by: null }, ct.by && ct.by.name, "doc"), off(p, { gives: null }, p && p.name, "bp"), off(ct.how, { how: null }, ct.how), off(ct.law, { law: null }, ct.law), off(ct.gives === "any", { gives: null }, "Gives a blueprint")].filter(Boolean));
    ctU.sets.classList.toggle("is-off", !!ct.q);
  }
  function ctWhere() {                                         // Any place, Stanton, Pyro, Nyx: always over the list
    const b = h("div", "seg ct-where"), at = new Map();
    b.setAttribute("role", "radiogroup");
    b.setAttribute("aria-label", "Where");
    for (const w of [null].concat(CT_WHERE.map((x) => x[1]))) {
      const i = h("input", ""), n = w ? h("small", "") : null;
      i.type = "radio";
      i.name = "ct-where";
      i.addEventListener("change", () => guarded("contracts", () => ctPick({ where: w })));
      at.set(w, { i: i, n: n });
      b.append(h("label", "seg__b", i, w || "Any place", n));
    }
    return { node: b, put: () => { for (const [w, x] of at) { const n = w ? ctLeft({ where: w }) : 1; x.i.checked = ct.where === w; x.i.disabled = !n && ct.where !== w; if (w) setText(x.n, n.toLocaleString("en-US")); } } };
  }
  const CT_ASKED = [["where", "where"], ["how", "whether on foot or in a ship"], ["law", "whether it is lawful"]];
  function ctHead(n) {
    const p = ct.gives !== "any" && ct.gives;
    show(ctU.head, !ct.q);
    show(ctU.about, !ct.q);                                    // its box in landscape
    show(ctU.bar, !ct.q);
    setText(ctU.title, p ? p.name : ct.by ? ct.by.name : ct.job ? ct.job.name : ct.kind ? ct.kind.name : ct.where || (ct.gives ? "Gives a blueprint" : ct.how || ct.law || "All contracts"));
    if (!ctIsSet()) { setText(ctU.say, ctMany(DATA.counts.rows, "title") + ". Type yours, as it stands in the mobiGlas, or pick who gives it."); return; }
    const no = CT_ASKED.map(([k, words]) => [ct[k] ? ctUnsaid(k) : 0, words]).filter((x) => x[0]);
    setText(ctU.say, ctMany(n, "title") + (p ? (n === 1 ? " gives it" : " give it") : "") + "." + no.map(([c, words]) => " " + ctMany(c, "more does", "more do") + " not say " + words + ".").join(""));
  }
  const ctInk = document.createElement("canvas").getContext("2d");
  function ctWords() {                                         // the empty box says as much as it has room for: a long job on the button beside it leaves little
    const i = ctBar.node.querySelector("input"), all = ["Find a title or company", "Find a title", "Find"];
    ctInk.font = getComputedStyle(i).font;                     // where the canvas does not know a narrow face it takes the words for wider than they are
    i.placeholder = all.find((s) => ctInk.measureText(s).width <= i.clientWidth) || all[2];
  }
  function ctNothing() {
    const back = (words, to) => ctButton("pbtn pbtn--quiet", () => ctPick(to), icon("x"), words);
    if (ct.q) return h("div", "ct-none", h("p", "ct-none__t", "No title fits."), h("p", "ct-none__s", "A name or a place in a title is put in by the game. Type the words around it."), back("Clear the search", {}));
    const all = [[ct.kind, ct.job ? ct.job.name : ct.kind && ct.kind.name, { kind: null, job: null }], [ct.by, ct.by && ct.by.name, { by: null }], [ct.gives, ct.gives === "any" ? "Gives a blueprint" : ct.gives && ct.gives.name, { gives: null }], [ct.where, ct.where, { where: null }], [ct.how, ct.how, { how: null }], [ct.law, ct.law, { law: null }]];
    return h("div", "ct-none", h("p", "ct-none__t", "No title fits all of this."), h("p", "ct-none__s", "Take off one of them."), h("div", "ct-none__b", all.filter((x) => x[0]).map((x) => back(x[1], x[2]))));
  }

  // ---- the list
  const ctRow = (r) => { const li = ctLook.row(r); ctU.rows.set(r, li); return li; };
  function ctDraw() {
    const front = ctFront() && !ct.only.length, lines = ct.q ? ctLines(ct.q) : { all: [], rest: 0 };
    ctList = ct.q ? ctFind(ct.q) : ctIsSet() ? ctByRank.filter((r) => ctStays(ct, r)) : ct.only;
    if (!ct.q) ct.open = ct.open.filter((r) => ctList.includes(r));                    // one opened in a search may not be among what is set
    ctBar.at((ct.job || ct.kind || { name: "All" }).name, !!ct.q);
    if (!ct.q) { setText(ctU.done, ctIsSet() ? "Show " + ctMany(ctList.length, "title") : "Show the companies"); ctPicker(); ctU.where.put(); ctWords(); }
    ctSets();
    ctHead(ctList.length);
    show(ctU.hits, lines.all.length > 0);
    ctU.hits.replaceChildren(...lines.all.map((x) => h("li", "", ctButton("ct-hit", () => ctPress(x.set), x.mark ? icon(x.mark, "ct-ic") : h("span", "ct-ic"), h("span", "ct-hit__n", x.name), h("span", "ct-hit__s", x.say), icon("down", "ct-go")))),
      ...(lines.rest ? [h("li", "", ctButton("ct-hit ct-hit--rest", () => { ct.prints = true; ctDraw(); }, icon("plus", "ct-ic"), h("span", "ct-hit__n", ctMany(lines.rest, "more blueprint"))))] : []));
    show(ctU.found, !!ct.q && ctList.length > 0);
    setText(ctU.foundSay, ctList.length === 1 ? "1 fits" : ctList.length.toLocaleString("en-US") + " fit");
    show(ctU.cols, ctList.length > 0);
    ctU.rows.clear();
    ctU.list.replaceChildren(...(front ? ctGivers.map(ctLook.company) : ctList.slice(0, ct.show).map(ctRow)));
    ctEnd(front || lines.all.length > 0);
    ctKeep();
  }
  function ctEnd(some) {
    const rest = ctList.length - ct.show;
    ctU.end.replaceChildren(...(!ctList.length ? (some ? [] : [ctNothing()]) : rest > 0 ? [ctButton("pbtn pbtn--quiet ct-more2", ctMore, icon("down"), rest > CT_PAGE ? "Show " + CT_PAGE + " more of " + rest.toLocaleString("en-US") : "Show the last " + rest)]
      : ctFront() ? [ctButton("pbtn pbtn--quiet ct-more2 ct-all", () => ctPick({}), "All companies")] : []));
  }
  function ctMore() {                                          // the next ones under the others; the keyboard goes on at the first of them
    const more = ctList.slice(ct.show, ct.show + CT_PAGE).map(ctRow);
    ct.show += CT_PAGE;
    ctU.list.append(...more);
    ctEnd(true);
    more[0].firstChild.focus({ preventScroll: true });
  }
  function ctAgain(r) {                                        // one row anew, in its place; the keyboard stays on its line
    const was = ctU.rows.get(r), held = was.contains(document.activeElement);
    was.replaceWith(ctRow(r));
    if (held) ctU.rows.get(r).firstChild.focus({ preventScroll: true });
  }
  function ctTurn(r) {                                         // opened or closed; more than one may stand open. Closed from deep inside, its line comes to stand at the top
    const open = !ct.open.includes(r);
    ct.open = ct.open.filter((x) => x !== r).concat(open ? [r] : []);
    if (!open) ct.all.delete(r);
    ctAgain(r);
    if (!open && ctU.rows.get(r).getBoundingClientRect().top < (parseFloat(getComputedStyle(document.documentElement).scrollPaddingTop) || 0)) alone.top(ctU.rows.get(r));
    ctKeep();
  }

  // ---- what is set, changed: the letters go, the list begins anew, and the page goes up to where the bar stands
  function ctUp() {
    const y = ctU.page.getBoundingClientRect().top;
    if (y < 0) window.scrollBy(0, y);
  }
  function ctPick(to, stay) {                                  // `stay`: picked in the open picker, which on a phone stays open
    Object.assign(ct, to, { q: "", show: CT_PAGE, open: [], only: [], prints: false });
    if ("kind" in to) ct.jobs = false;
    ct.all.clear();
    ctBar.text("");
    if (!stay) ctBar.shut();
    ctDraw();
    ct.moved = true;
    if (!stay) ctUp();
  }
  function ctPress(set) {                                      // a line of the search. What would leave nothing beside it goes
    const with_ = { ...ct, ...set };
    ctPick(DATA.rows.some((r) => ctStays(with_, r)) ? set : { kind: null, job: null, where: null, how: null, law: null, gives: null, by: null, ...set });
  }
  function ctQuery(q) {                                        // what is set is only out of sight: it is back when the letters go
    Object.assign(ct, { q: q, show: CT_PAGE, only: [], prints: false });
    ctDraw();
    ctUp();
  }

  // ---- the page stands
  const ctBar = alone.bar({ pick: "Pick a kind of contract", find: "Find a title or company", query: ctQuery });
  (() => {
    ctBar.node.querySelector("input").setAttribute("aria-label", "Find a contract by its title, its company, a kind of job or a blueprint it gives");
    ctU.done = ctButton("pbtn ct-done", () => { ctBar.shut(); ctUp(); });
    ctBar.node.querySelector(".bar__at").addEventListener("click", () => {             // the frame goes back to where the page stood; with another list there it goes up
      if (!ctBar.node.classList.contains("is-open") && ct.moved) ctUp();
      ct.moved = false;
    });
    ctU.sets = h("div", "ct-sets");
    ctU.title = h("h2", "ct-title", "");
    ctU.say = h("p", "ct-say", "");
    ctU.say.setAttribute("role", "status");
    ctU.head = h("div", "ct-h", ctU.title, ctU.say);
    ctU.about = h("div", "ct-about frame");
    ctU.where = ctWhere();
    ctU.bar = h("div", "ct-bar", ctU.where.node);
    ctU.hits = h("ul", "ct-hits");
    ctU.foundSay = h("span", "", "");
    ctU.found = h("p", "ct-found", h("span", "cap", "Titles"), ctU.foundSay);
    ctU.found.setAttribute("role", "status");
    ctU.cols = h("div", "ct-cols", h("p", "cap", "Contract"), h("p", "cap", "Where and rank"), h("p", "cap", "Risk and more"));
    ctU.list = h("ol", "ct-list");
    ctU.end = h("div", "ct-end");
    const side = h("div", "ct-side", ctBar.node, ctU.sets), main = h("div", "ct-main frame", ctU.bar, ctU.hits, ctU.found, ctU.cols, ctU.list, ctU.end);
    const place = () => {                                      // in landscape the head stands under the picker, else over the list
      if (alone.layout() === "landscape") { ctU.about.append(ctU.head); side.append(ctU.about); } else { ctU.about.remove(); main.prepend(ctU.head); }
    };
    ctU.page = h("div", "ct", side, main);
    alone.root.append(ctU.page);
    alone.onLayout(place);
    window.addEventListener("resize", ctWords);
    place();
    alone.address.on(() => { ctBar.text(""); ctRead(); ctDraw(); if (ct.open.length) alone.top(ctU.rows.get(ct.open[ct.open.length - 1])); });
    const y = history.state && history.state.y;                // a page loaded again: so many rows that it can be scrolled to where it stood, which host.js then does
    ctRead();
    ctDraw();
    while (num(y) && ct.show < ctList.length && document.documentElement.scrollHeight < y + window.innerHeight) { ct.show += CT_PAGE; ctDraw(); }
    if (ct.open.length && !num(y)) document.addEventListener("DOMContentLoaded", () => { const r = ct.open[ct.open.length - 1]; if (r && ctU.rows.has(r)) alone.top(ctU.rows.get(r)); });
  })();
