/* The dashboard page (stage 3): the status strip, the alerts, the view the service chose (or the
   one picked by hand), the event feed and the desk controls, fed by one event stream from the
   local service. Look: direction B, "Avionics". Everything the views show comes from the
   message's `board` (dashboard/STATE.md); the strip's joystick check and the feed come from its
   `state`, as in stage 2.

   - One event stream (/api/stream). The browser reconnects by itself after a network error,
     using the server's `retry:` value; after an HTTP error (the page cap, a restart) it gives up,
     so this script opens a new one a few seconds later. A stream that stays open but brings
     neither a state nor the service's keepalive event for over two keepalive intervals counts as
     lost too (a hung service): the banner goes up and the page connects again.
   - One one-second timer for every clock, countdown and count-up. Each tick computes the time
     from the system clock (and, in a replay, from the replay clock's anchor), so a page that was
     paused is right again at once. It writes only the texts that changed.
   - Views are built from blocks. A block is rebuilt only when its own data changed (compared as
     JSON); the rest of the view is left alone. Text from the game's log or the plan is only ever
     set as text (text nodes and textContent), never parsed as markup.
   - A view that does not fit its region drops its least important blocks (`data-cut`, the
     highest number first) until it does, measured after each change and each resize, never on
     the tick.
   - Changes (a view picked by hand, back to Live, a quick timer added or removed) go through
     `request()`, the same call as `window.scdash.post()`. Nothing on the page changes until the
     service's next message shows the change; a change that was refused is said so in the toast. */
"use strict";

(function () {
  const TOKEN = document.querySelector('meta[name="scdash-token"]').getAttribute("content");

  // ------------------------------------------------------------------ choices, kept in one place
  const SHOW_MINOR = false;            // minor lines (zones, menus, storage) stay out of the page feed
  const FULL_ALERTS = 1;               // alerts drawn in full; the rest one line each
  const TOAST_SECONDS = 7;             // how long a refused change is said
  const QUICK_MINUTES = [5, 10, 15, 30, 60, 120];   // the quick timer buttons
  const QUICK_LABEL = "Timer";         // a quick timer's name when none is typed
  const MAX_OTHER_TIMERS = 3;          // timers listed under the Now view's countdown
  const MAX_ORES = 3;                  // ores drawn on the Mining view (the rest are named)
  const MAX_PICKS = 6;                 // picked ores, all drawn: past MAX_ORES as half cards
  const CTL_KEEP = 6;                  // controls kept in a crowded view (the table's order); the rest go first (Mining: after its cards' lines)
  // The controls block's type steps (DECISIONS PG-14): before
  // anything else gives way the fit steps the block's text down through these sizes, the 12 px floor the
  // user's; each step is a unit of the fit at CTL_SHRINK, above every data-cut of a view with the block
  // (but Mining's ground strip, SPARE_AT).
  // style.css holds a `.ctl[data-step="N"]` rule for each N, and the static tests hold the two together.
  const CTL_SHRINK = 8;
  const CTL_STEPS = "18 16 14 12";
  // The keys beside the controls (plan T781 §4.11, stage P1; DECISIONS PG-30): a block that draws at
  // least one key line is "keyed", and its own parts give way before anything of the view's, in this
  // order: the keyboard-only list's rows (last first), the type steps (CTL_SHRINK), the controls past
  // the first CTL_KEEP, then every key line at once (the keys unit: the head then says "keys in the rig
  // reference"). A view that sets its own `rowAt` keeps it (Mining's 2.45, PG-13: there the keys go
  // before the rows). A block with no key line keeps today's levels.
  const CTL_ROWS_AT = 7;               // a control past the first CTL_KEEP in a block with no key line (as before)
  const CTL_LIST_AT = 8.5;             // a keyboard-only list row: before the type steps
  const CTL_KEYED_ROWS_AT = 7.95;      // a keyed block's control past the first CTL_KEEP: after the steps
  const CTL_KEYS_AT = 7.9;             // the keys unit: after the block's own rows, above every view's data-cut
  // what is drawn of the payload at most (more is cut, not an error): list rows, parts of a row, actions
  // of a part, inputs of an action, words of a press, entries of `was`
  const KEYS_MAX = Object.freeze({ list: 16, parts: 3, actions: 3, inputs: 6, words: 4, was: 4 });
  // An action's inputs looked at, at most, before they are put in device order and cut to KEYS_MAX.inputs
  // (review T803 F4: cut first, a controller press past the sixth input was the one lost); a bound, so a
  // hostile payload stays cheap. A list's and the hands block's "+N more" say at most KEYS_MORE_MAX (an absurd `total`, 1e300,
  // would print "+1e+300 more").
  const KEYS_SCAN = 64;
  const KEYS_MORE_MAX = 9999;
  const KEY_DEVS = ["pad", "kb", "mouse"];   // the drawn order, everywhere: controller, keyboard, mouse (D3)
  // The rig reference's "Off the rig" pages (plan T781 §4.11 surface 5, stage P3; DECISIONS RG-9): the
  // complete lists of actions.json's `lists`, each page fetching the list as Find does. One button on the
  // head's second row, at its left, opens them (the user's choice of Dec 14); the four are the page's own
  // tabs. KX_ACTS: the
  // Keyboard only page's panes, in order; KX_FAMS: the Hand tools page's groups (context "tool.<family>").
  const KX_PAGES = [["kx:kb", "Keyboard only"], ["kx:ground", "Ground vehicle"], ["kx:tools", "Hand tools"], ["kx:foot", "On foot"]];
  const KX_PAGE_IDS = new Set(KX_PAGES.map((p) => p[0]));
  const KX_ACTS = [["travel", "Travel · keyboard and mouse only"], ["mining", "Mining"], ["salvage", "Salvage"], ["combat", "Combat"],
                   ["cargo", "Cargo"]];
  const KX_FAMS = ["tractor", "mining", "salvage_repair", "other"];
  const KX_ITEMS = 200;                // the items of one list (and the tools) kept at most
  // The hands block (plan T781 §4.11 surface 4, stage P2; DECISIONS VW-58): the controller's and the
  // keyboard's controls while the hands are off the rig (`hands.context` one of HANDS_CONTEXTS). On the
  // five activity views it stands in the strip's place, at the strip's block level and row level
  // (HANDS_STRIP_VIEWS: the view's own `controlsBlock` call site); on HANDS_FOOT_VIEWS it is the view's
  // last block, at its foot, with every unit of it in HANDS_BAND, above every `data-cut` of the view's
  // own, so the fit drops the whole block before it touches anything of the view's (KY-V19). Its kept
  // part, the head, the name and the first group's first CTL_KEEP rows, carries the block's level.
  const HANDS_CONTEXTS = ["ground", "tool", "foot"];
  const HANDS_STRIP_VIEWS = new Set(["travel", "mining", "salvage", "combat", "cargo"]);
  const HANDS_FOOT_VIEWS = new Set(["now", "mission", "contracts", "refinery", "crafting", "selling", "trade"]);
  const HANDS_LATER_AT = 7.5;          // in the strip's place: a row of a group after the first (after the type steps)
  const HANDS_BAND = Object.freeze({   // on HANDS_FOOT_VIEWS, highest first (KY-V20)
    steps: 9.8,                        // its type steps (the block's own data-shrink)
    later: 9.5,                        // a row of a group after the first
    rows: 9.3,                         // a row of the first group past the CTL_KEEP-th
    chip: 9.2,                         // a head timer chip (timerChip), while such a block is in the view
    block: 9.1,                        // the block: its head, its name and the first CTL_KEEP rows
  });
  const CHIP_AT = 6;                   // a head timer chip otherwise (as before stage P2)
  const SITE_LATE = Object.freeze({    // a place's services on Now (T1079): the view was whole without them, so they go
    shops: 19.9,                       // before everything it had, the hands block too: first the shop rows, all at once,
    block: 19.8,                       // then the block ("Shops here" with it)
  });
  const SPARE_AT = 20;                 // a block that costs nothing (spare(), Mining's ground strip): before every other level
  const HANDS_MAX = Object.freeze({ groups: 2, rows: 16 });   // drawn at most, over both groups (KEYS_MAX inside a row)
  const HANDS_GRID = 64;               // the held height's grid: Chromium lays out in 1/64 px (LayoutUnit)
  const HIDE_ALERT_THE_VIEW_SHOWS = true;   // the Preflight view's failure is not repeated as an alert above it
  const ALERTS_SHOWN = 3;              // alerts drawn at most (the most severe first); the rest are a "+N more" line
  const REQUEST_SECONDS = 8;           // a change with no answer by then is given up and said so
  const CHANGE_HOLD_MS = 2500;         // the controls wait at most this long for the message that shows a change
  const MOVED_MS = 450;                // a click this soon after the list under it was redrawn is not taken
  const QUIET_INTERVALS = 2;           // no state and no keepalive for this many keepalive intervals...
  const QUIET_EXTRA_MS = 3000;         // ...plus this: the service counts as gone (a hung one included)
  const FAR_TIMER_HOURS = 3;           // Now: a countdown further out than this is drawn small, the next step leads
  // Every view the service can send, its label and icon. The picker lists all but "reference",
  // which has a switcher cell of its own. A renderer for each is in RENDERERS below.
  const VIEW_LIST = [
    ["now", "Now", "dot"], ["travel", "Travel", "jump"], ["daylight", "Daylight", "sun"], ["mining", "Mining", "pick"],
    ["salvage", "Salvage", "salv"], ["combat", "Combat", "target"], ["cargo", "Cargo", "box"],
    ["mission", "Mission", "doc"], ["contracts", "Contracts", "flag"], ["refinery", "Refinery", "flask"], ["crafting", "Crafting", "doc"], ["trade", "Trade", "coin"],
    ["ship", "Ship", "ship"], ["me", "Me", "walk"], ["game", "Game", "pad"],     // the status pages (plan T1049, stage EP1)
    ["selling", "Selling", "sell"],
    ["preflight", "Preflight", "stick"], ["idle", "Idle", "moon"], ["reference", "Rig reference", "stick"],
  ];
  const VIEW_LABEL = Object.fromEntries(VIEW_LIST.map((v) => [v[0], v[1]]));
  const VIEW_ICON = Object.fromEntries(VIEW_LIST.map((v) => [v[0], v[2]]));
  // Views drawn as an activity (a head, a hero, the controls): their feed is 3 lines in landscape.
  const SHORT_FEED = new Set(["travel", "mining", "salvage", "combat", "cargo", "mission", "refinery",
                              "crafting", "selling", "preflight", "idle", "trade", "daylight"]);

  const $ = (id) => document.getElementById(id);
  const ui = {
    app: $("app"), body: document.body, frame: $("stage"),
    fitK: $("fitnote-k"), fitPct: $("fitnote-pct"),
    offline: $("offline"), offlineDetail: $("offline-detail"),
    clock: $("s-clock"), date: $("s-date"), replay: $("s-replay"),
    stateBox: $("b-state"), state: $("s-state"),
    sticksBox: $("b-sticks"), sticks: $("s-sticks"), sticksNote: $("s-sticks-note"),
    sessionK: $("s-session-k"), session: $("s-session"),
    loc: $("s-loc"), shipK: $("s-ship-k"), ship: $("s-ship"),
    swLive: $("sw-live"), swLiveT: $("sw-live-t"), swMore: $("sw-more"), swRig: $("sw-rig"),
    panel: $("panel"), panelAuto: $("panel-auto"), picks: $("picks"), panelLive: $("panel-live"),
    qlist: $("qlist"), qnone: $("qnone"), qlabel: $("q-label"), qmins: $("qmins"),
    toast: $("toast"),
    layer: $("layer"), panelPicked: $("panel-picked"), ppick: $("ppick"),   // stage P4b: the picker
    pickbar: $("pickbar"), pickbarView: $("pickbar-view"), pickbarWhy: $("pickbar-why"), pickbarLive: $("pickbar-live"),
    alerts: $("alerts"),
    view: $("view"), host: $("view-host"),
    planNote: $("plan-note"), planNoteT: $("plan-note-t"),
    feed: $("feed"), feedList: $("feed-list"), feedEmpty: $("feed-empty"),
    stats: $("stats"),                // the stats panel beside the feed (T658 stage S3)
  };

  let payload = null;                 // the last message the service sent
  let anchor = { rate: 1, real: 0, virtual: 0 };   // live: the system clock itself
  let source = null;                  // the EventSource
  let lastMessageAt = null;           // Date.now() of the last message
  let lostAt = Date.now();            // when the stream was lost (now: not connected yet)
  let reconnectTimer = null;
  let heardAt = null;                 // Date.now() of the last state or keepalive (or of connecting)
  let quietMs = 15000 * QUIET_INTERVALS + QUIET_EXTRA_MS;   // until the first keepalive gives the interval
  let lastTickAt = Date.now();
  // Which instance served this page (pid/start, from the HTML): compared from the first message on.
  const servedBy = document.querySelector('meta[name="scdash-instance"]').getAttribute("content");
  let serviceId = /^\d+\//.test(servedBy) ? servedBy : null;
  const feedItems = new Map();        // line id -> {li, rev, ...}
  const lives = { strip: [], alerts: [], panel: [] };   // tick functions outside the view's blocks
  let toastUntil = 0;
  let busy = false;                   // one change at a time
  let qlistAt = 0;                    // when the quick timers' list was last redrawn

  // Feed line kinds -> icon and tone (anything else: a dot).
  const ICONS = {
    quantum_target: "jump", quantum_arrived: "jump", quantum_obstructed: "warn",
    inventory_location: "pin", location_inventory: "pin", session_start: "dot", spawned: "flag",
    hangar_queue: "clock", hangar_ready: "check", ship_retrieved: "ship", seat_left: "ship",
    channel_joined: "ship", vehicle_destroyed: "ship", fatal_collision: "stop",
    contract_accepted: "doc", contract_complete: "check", objective_new: "doc", objective_complete: "check",
    mission_ended: "doc", refinery_done: "ok", refinery_sell: "flask", blueprint: "ok",
    shop_buy: "coin", shop_sell: "coin", commodity_buy: "coin", commodity_sell: "coin", rental: "coin",
    joystick: "stick", profile_loaded: "stick", incapacitated: "stop", emergency: "stop", injury: "warn",
  };
  const OK_KINDS = new Set(["refinery_done", "blueprint", "contract_complete", "hangar_ready"]);

  // ---------------------------------------------------------------- helpers

  // What stands between two marks is cut into the pages that stand alone too (tools/pages.py).
  // It may use nothing from outside the marks but what web/alone/host.js gives.
  // [alone: kit]
  let liveResized = null;              // during the tick's view texts: false, then true once one changed its length
  function setText(node, text) {
    if (node.textContent !== text) {
      if (liveResized === false && node.textContent.length !== String(text).length) liveResized = true;
      node.textContent = text;
    }
  }
  function setTip(node, text) {        // a text that may end in an ellipsis: the whole of it in the title too
    const s = text === null || text === undefined ? "" : String(text);
    setText(node, s);
    if (node.title !== s) node.title = s;
  }
  function setClass(node, cls) {
    if (node.className !== cls) node.className = cls;
  }
  function show(node, on) {
    if (node.hidden === on) node.hidden = !on;
  }
  // [alone: end]
  function nowMs() {
    return anchor.virtual + (Date.now() - anchor.real) * anchor.rate;
  }
  function parseIso(text) {
    return text ? Date.parse(text) : null;
  }
  // [alone: kit]
  function num(x) {
    return typeof x === "number" && isFinite(x);
  }
  // [alone: end]
  const TIME = new Intl.DateTimeFormat("en-US", { hour: "numeric", minute: "2-digit" });
  const DATE = new Intl.DateTimeFormat("en-US", { weekday: "short", month: "short", day: "numeric" });
  // [alone: kit]
  const two = (n) => String(n).padStart(2, "0");
  // [alone: end]
  function hms(ms) {                   // 1:02:03, never negative
    const s = Math.max(0, Math.floor(ms / 1000));
    return Math.floor(s / 3600) + ":" + two(Math.floor((s % 3600) / 60)) + ":" + two(s % 60);
  }
  function hm(ms) {                    // 1:02
    const s = Math.max(0, Math.floor(ms / 1000));
    return Math.floor(s / 3600) + ":" + two(Math.floor((s % 3600) / 60));
  }
  function minSec(ms) {                // 13 min 05 s
    const s = Math.max(0, Math.floor(ms / 1000));
    return Math.floor(s / 60) + " min " + two(s % 60) + " s";
  }
  function dateWords(iso) {            // "2026-10-19" -> "Oct 19"
    const m = /^(\d{4})-(\d{2})-(\d{2})/.exec(iso || "");
    if (!m) return iso || "";
    return ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"][+m[2] - 1] + " " + (+m[3]);
  }

  // [alone: kit]
  /* A node: h(tag, classes, ...children). A string child becomes a text node, never markup;
     null, false and "" are skipped; arrays are flattened. */
  function h(tag, cls, ...kids) {
    const n = document.createElement(tag);
    if (cls) n.className = cls;
    add(n, kids);
    return n;
  }
  function add(n, kids) {
    for (const k of kids) {
      if (k === null || k === undefined || k === false || k === "") continue;
      if (Array.isArray(k)) add(n, k);
      else if (typeof k === "string" || typeof k === "number") n.appendChild(document.createTextNode(String(k)));
      else n.appendChild(k);
    }
    return n;
  }
  // [alone: end]
  /* A text from data, bounded: one line with an ellipsis (`lines` 1) or clamped to `lines`;
     the whole text stays in the title for the mouse. */
  function t(tag, cls, text, lines) {
    const n = h(tag, (cls ? cls + " " : "") + "clamp" + (lines || 1), text === null || text === undefined ? "" : String(text));
    if (text) n.title = String(text);
    return n;
  }
  /* A lead: a view's main words (plan T390 §5; DECISIONS PG-15). Built like t(), but with no clamp
     class: `data-lead` names its role, `data-built` the lines it is built with, and fitText() writes
     the lines it is drawn on (`data-lines`, which the stylesheet's `.lead` rules clamp) and, when it
     does not fit, a smaller size from the type scale. A name steps down to `--t-2xl`, then takes a
     second line; a sentence steps down to `--t-xl`, then takes one line more than built; a cell's name (a
     name in a column of figures: Combat's ship, stage W3, TY-R15) steps down to `--t-m`, then takes one line
     more than built, which is never taller than its built lines at its own size. */
  const LEADS = Object.freeze({           // a view's main words; fitText() keeps them whole (plan T390)
    name:     { floor: "2xl", max: (built) => Math.max(built, 2) },   // lines it may reach
    sentence: { floor: "xl",  max: (built) => built + 1 },
    cell:     { floor: "m",   max: (built) => built + 1 },            // a name in a column of figures (Combat's ship)
  });
  const LEAD_TOKENS = ["4xl", "3xl", "2xl", "xl", "l", "m"];          // the scale, largest first ("l" and "m" for a cell)
  function lead(tag, cls, text, role, lines) {      // like t(), for a lead: no clamp class, the fit sets its lines
    const n = h(tag, (cls ? cls + " " : "") + "lead", text === null || text === undefined ? "" : String(text));
    n.dataset.lead = role;
    n.dataset.built = String(lines || 1);
    n.dataset.lines = String(lines || 1);
    if (text) n.title = String(text);
    return n;
  }
  // [alone: kit]
  function icon(name, extra) {
    const NS = "http://www.w3.org/2000/svg";
    const svg = document.createElementNS(NS, "svg");
    svg.setAttribute("class", "i" + (extra ? " " + extra : ""));
    svg.setAttribute("aria-hidden", "true");
    const use = document.createElementNS(NS, "use");
    use.setAttribute("href", "#i-" + name);
    svg.appendChild(use);
    return svg;
  }
  // [alone: end]
  function cut(node, n) {              // a block the view may drop when it does not fit (higher first)
    node.dataset.cut = String(n);
    return node;
  }
  function fresh(node, n) {            // a block a view gained from the tables (stage P5): it goes first, and
    node.dataset.fresh = "";           // comes back only when nothing more important stays dropped (fit())
    return cut(node, n);
  }
  function spare(node) {               // a block that costs no block and no line (T1139): it goes before everything and is tried
    node.dataset.spare = "";           // back after everything, in the room the rest leaves (fit()'s last pass)
    node.__late = true;                // no level of the view's own: the hands block need not go above it
    return cut(node, SPARE_AT);
  }
  /* A row of a list the fit may drop (an objective, a control past the first six, an ore, another
     contract, a sell line, a note): a "+N more" line in its list then says how many were left out
     (T142: the fit used to drop them without a word). `name` is what a "names" line calls it.
     `drop`, when given, is the row's place in the order its list is dropped in, 0 first: the fit
     reads it after `data-cut`, in place of the rows' order on the page (fit(), T149). */
  function countRow(node, n, name, drop) {
    cut(node, n);
    node.dataset.row = name || "";
    if (drop !== undefined) node.dataset.drop = String(drop);
    return node;
  }
  /* The quiet line that says what of its list is not drawn: `base` rows the service left out, plus
     the rows the fit dropped, counted by writeMore() in its scope (the nearest [data-more-scope],
     else its parent). `side`: "below" (the rows after the list's current objective, or all of them:
     "+ 3 more"), "above" (the rows before it: "2 more above"), "names" (`base` a list of names, and
     the dropped rows' names first: "Also: Beryl, Gold"). Hidden while it would say nothing, and with
     `allSaid` while the fit dropped every row of its list (a head already counts them all). */
  function moreLine(tag, cls, side, base, allSaid) {
    const n = h(tag, "more " + cls);
    n.dataset.more = side;
    if (allSaid) n.dataset.moreAll = "said";
    n.dataset.base = side === "names" ? JSON.stringify(Array.isArray(base) ? base.map(String) : [])
                                      : String(num(base) && base > 0 ? Math.floor(base) : 0);
    writeMoreOne(n);
    return n;
  }
  function writeMore() {
    for (const n of ui.host.querySelectorAll("[data-more]")) writeMoreOne(n);
    sxFoot();                          // a status page's line of the sections the fit dropped
  }
  function writeMoreOne(n) {
    const scope = n.closest("[data-more-scope]") || n.parentNode;
    const side = n.dataset.more;
    let rows = scope ? Array.from(scope.querySelectorAll("[data-row]")) : [];
    // a scope inside a scope (Crafting: a card's FROM, inside the cards' block) counts only its own rows
    if (scope && scope.dataset && scope.dataset.moreScope !== undefined) rows = rows.filter((r) => r.closest("[data-more-scope]") === scope);
    if (side !== "names") {
      const now = scope ? scope.querySelector(":scope > .obj--now") : null;
      if (now) rows = rows.filter((r) => !!(r.compareDocumentPosition(now) & Node.DOCUMENT_POSITION_FOLLOWING) === (side === "above"));
      else if (side === "above") rows = [];
    }
    const dropped = rows.filter((r) => r.classList.contains("is-cut"));
    let text = "";
    if (n.dataset.moreAll === "said" && rows.length && dropped.length === rows.length) {
      text = "";
    } else if (side === "names") {
      let names = [];
      try { names = JSON.parse(n.dataset.base); } catch (err) { names = []; }
      const all = dropped.map((r) => r.dataset.row).concat(names);
      if (all.length) text = "Also: " + all.join(", ");
      if (n.title !== text) n.title = text;
    } else {
      const k = dropped.length + (+n.dataset.base || 0);
      // `data-word` (the contract tracker, stage TR2): the design's form, "+4 more held" or "+1 more"
      if (k) text = side === "above" ? k + " more above"
        : n.dataset.word !== undefined ? "+" + k + " more" + (n.dataset.word ? " " + n.dataset.word : "")
        : "+ " + k + " more";
    }
    setText(n, text);
    show(n, !!text);
  }
  function meter(fill, cls) {
    const m = h("span", "meter" + (cls ? " " + cls : ""), h("i"));
    m.style.setProperty("--v", String(Math.max(0, Math.min(1, num(fill) ? fill : 0))));
    return m;
  }
  function cap(text, cls) {
    return h("h2", "cap" + (cls ? " " + cls : ""), text);
  }

  // ---------------------------------------------------------------- the clock (one timer)

  /* Nothing a message holds can stop the one-second timer: each part runs guarded, and the next
     tick is set first. */
  function tick() {
    setTimeout(tick, 1000 - (Date.now() % 1000) + 5);
    const now = nowMs();
    guarded("clock", () => renderClock(now));
    for (const list of [lives.strip, lives.alerts, lives.panel]) for (const f of list) guarded("tick", () => f(now));
    // A view's live text that changed its length (a countdown going from "10:00:00" to "9:59:59", a
    // count-up gaining a digit at 10 h: hms() always prints the hours) changes what the view holds but
    // not its region, so no ResizeObserver fires: it is fitted again at the next frame. A tick that
    // changed no length fits nothing (T142). The live figures take tabular digits (style.css), so a
    // tick that keeps the length keeps the width too.
    liveResized = false;
    for (const blk of host.blocks.values()) for (const f of blk.live) guarded("tick", () => f(now));
    const resized = liveResized;
    liveResized = null;
    if (resized) queueFit();
    guarded("stats", statsTick);      // the stats panel's 3.5 s rule (T658 stage S3)
    if (toastUntil && Date.now() > toastUntil) hideToast();
    const wall = Date.now();
    const slept = wall - lastTickAt > 5000;   // a frozen or throttled tab: let the stream catch up first
    lastTickAt = wall;
    if (!slept && heardAt !== null && wall - heardAt > quietMs) quiet();
    if (lostAt !== null && wall - lostAt > 2000) showOffline(true);
  }
  /* Neither a state nor a keepalive for over two keepalive intervals, with the stream still open:
     the service is hung, or the connection died without an error. Say so at once and connect
     again; the next state or keepalive takes the banner down. */
  function quiet() {
    if (lostAt === null) lostAt = heardAt;
    heardAt = null;
    if (source) source.close();
    if (reconnectTimer === null) reconnectTimer = setTimeout(connect, 5000);
  }
  // [alone: kit]
  /* A part that throws is noted once in the console (per part and message) and the rest go on. */
  const noted = new Set();
  function guarded(part, fn) {
    try {
      return fn();
    } catch (err) {
      const key = part + ": " + String(err && err.message || err);
      if (!noted.has(key) && noted.size < 200) {
        noted.add(key);
        console.warn("dashboard page: " + key, err);
      }
      return undefined;
    }
  }
  // [alone: end]

  // ---------------------------------------------------------------- the base color

  /* The page's colors come from /theme.css alone: the message names the
     current sheet's revision (service.theme.rev) and carries no color, and the page derives
     nothing. The applied revision is the --theme-rev the applied sheet sets (style.css sets
     none, so a /theme.css that did not load reads as ""). When the wanted one differs, a link to
     the new sheet goes in right after the current one, and the old link is removed once the new
     one has loaded, so nothing flashes; a link that fails is removed, and the page tries again
     5 s later (one timer at most). A revision that is not "r" and 12 hex digits is never used,
     and a load that brought another revision than the one asked for (the base changed again
     meanwhile) waits for the next message instead of asking again. */
  const THEME_REV = /^r[0-9a-f]{12}$/;
  const THEME_RETRY_MS = 5000;
  let themeLink = document.getElementById("theme-css");   // the applied sheet's link
  let themeApplied = appliedTheme();
  let themeWanted = null;
  let themeAsked = null;              // the revision of the last link that loaded
  let themeLoading = null;            // the link being loaded
  let themeRetry = null;              // the retry after a link that failed

  function appliedTheme() {
    return getComputedStyle(document.documentElement).getPropertyValue("--theme-rev").trim();
  }
  function applyTheme(t) {
    if (!t || typeof t !== "object" || typeof t.rev !== "string" || !THEME_REV.test(t.rev)) return;
    themeAsked = null;                // each message may ask once (a base changed twice in one merge)
    themeWanted = t.rev;
    swapTheme();
  }
  function swapTheme() {
    if (themeLoading !== null || themeRetry !== null || themeWanted === null) return;
    if (themeWanted === themeApplied || themeWanted === themeAsked) return;
    const rev = themeWanted;
    const link = document.createElement("link");
    link.setAttribute("rel", "stylesheet");
    link.addEventListener("load", () => {
      if (themeLink && themeLink !== link) themeLink.remove();
      themeLink = link;
      themeLoading = null;
      themeAsked = rev;
      themeApplied = appliedTheme();
      swapTheme();                    // a newer revision may have come while this one loaded
    });
    link.addEventListener("error", () => {
      link.remove();
      themeLoading = null;
      themeRetry = setTimeout(() => { themeRetry = null; swapTheme(); }, THEME_RETRY_MS);
    });
    link.setAttribute("href", "/theme.css?v=" + rev);
    themeLoading = link;
    if (themeLink && themeLink.parentNode) themeLink.after(link);
    else document.head.appendChild(link);
  }

  function renderClock(now) {
    const d = new Date(now);
    setText(ui.clock, TIME.format(d));
    setText(ui.date, DATE.format(d));
  }

  // ---------------------------------------------------------------- the frame

  /* The page's layout, page.orientation (stage S2). The
     stylesheet lays the page out in the frame (.stage) and fits a layout forced on a window of the
     other shape by itself, from data-orient on <html>, which the served page already carries: so
     the first paint is fitted, and a fault here cannot leave the page blank. The script only sets
     data-orient from a message (one of the three words, else nothing), writes the note's words
     (when it starts, on a resize of the window and when the setting changes), and divides what it
     measures on the screen by drawnScale(). Nothing here runs on the tick. */
  const ORIENTS = new Set(["auto", "landscape", "portrait"]);
  /* page.controls (plan DX §5.8, stage DX-P1): the controls block on Travel, Mining, Salvage, Combat
     and Cargo hidden or shown. The page's one copy of the word: set only in applyPage, read in
     controlsBlock, which returns no block while it is "hide", and in rigHidden (the two single lines about
     the rig: Travel's knob step on arrival, Cargo's "At a stop"), so the views' other blocks get the room
     in the render that carries the change (applyPage runs before renderView; no reload). Only the
     text "show" shows it; a message without `service.page` or without the key hides it, as the
     service's own default does since Dec 12 (DECISIONS ST-11; until then any other value showed it). */
  let ctlWord = "hide";
  function rigHidden() { return ctlWord === "hide"; }
  const KNOB_STEP = /^Turn the mode knob to [A-Z][a-z]+ \(.+\)\.$/;   // views._arrive_list's sentence, and no other
  function applyPage(pg) {
    ctlWord = pg && typeof pg === "object" && pg.controls === "show" ? "show" : "hide";   // before the layout's early returns
    const want = pg && typeof pg === "object" ? pg.orientation : null;
    if (typeof want !== "string" || !ORIENTS.has(want)) return;
    if (document.documentElement.dataset.orient === want) return;
    document.documentElement.dataset.orient = want;
    writeFitNote();
    // the desk panel and the toast were placed in the old layout: the panel is put under its button
    // again, and the toast, about a change made in that layout, goes (review T076, F3)
    if (!ui.panel.hidden) openPanel();
    hideToast();
  }
  function writeFitNote() {           // the stylesheet shows the note only beside a frame drawn to fit
    const want = document.documentElement.dataset.orient;
    if (want === "landscape" || want === "portrait") {
      setPct = Math.round(100 * drawnScale() / zoom());
      setText(ui.fitK, (want === "portrait" ? "Portrait" : "Landscape") + " layout");
      setText(ui.fitPct, setPct + " %");
    } else {
      setPct = null;
    }
    guarded("settings", writeSetLayout);   // the settings pop-up's layout line names the same percentage
  }

  // ---------------------------------------------------------------- the stream

  function connect() {
    reconnectTimer = null;
    if (source) source.close();
    source = new EventSource("/api/stream");
    heardAt = Date.now();               // the quiet clock starts with the connection
    source.addEventListener("state", (e) => {
      let p;
      try { p = JSON.parse(e.data); } catch (err) { return; }
      lastMessageAt = heardAt = Date.now();
      lostAt = null;
      showOffline(false);
      render(p);
    });
    // The stats panel's side event (T658 stage S3): drawn into the panel alone, and not proof of life (only
    // `state` and `keepalive` are), so a service that sends stats but no keepalive still counts as hung.
    source.addEventListener("stats", (e) => guarded("stats", () => onStats(e.data)));
    // The service's keepalive (data: its interval in seconds): proof of life, nothing to draw.
    source.addEventListener("keepalive", (e) => {
      const every = parseFloat(e.data);
      if (num(every) && every >= 0.1 && every <= 600) quietMs = Math.round(every * QUIET_INTERVALS * 1000) + QUIET_EXTRA_MS;
      heardAt = Date.now();
      if (lostAt !== null) { lostAt = null; showOffline(false); }
    });
    source.onerror = () => {
      if (lostAt === null) lostAt = Date.now();
      if (source.readyState === EventSource.CLOSED && reconnectTimer === null) {
        reconnectTimer = setTimeout(connect, 5000);
      }
    };
  }

  function showOffline(on) {
    if (on) {
      setText(ui.offlineDetail, lastMessageAt
        ? "Last update " + TIME.format(new Date(lastMessageAt)) + ". Retrying by itself"
        : "Nothing has arrived yet. Retrying by itself");
    }
    const was = !ui.offline.hidden;
    show(ui.offline, on);
    ui.body.classList.toggle("is-offline", on);
    // the settings pop-up says so too, and disables its controls: only when it changes, not every tick
    if (was !== on && sp.dlg.open) guarded("settings", fillSettings);
  }

  // ---------------------------------------------------------------- rendering

  /* One message: each part drawn guarded, so a part that cannot be drawn leaves the others, the
     tick and the next message working. A clock that is not usable keeps the last good one. */
  function render(p) {
    if (!p || typeof p !== "object") return;
    const svc = p.service && typeof p.service === "object" ? p.service : null;
    // A restarted service has a new token: this page's would be refused. Load the page again.
    if (svc && num(svc.pid)) {
      const id = svc.pid + "/" + svc.started;
      if (serviceId !== null && id !== serviceId) {
        if (source) source.close();
        window.location.reload();
        return;
      }
      serviceId = id;
    }
    // Stage S4: the terminal switched on or off while the page was open. Its policy and its region are
    // the ones it was served with, so it loads again (not sooner than TERM_RELOAD_MS after it loaded).
    if (svc && typeof svc.terminal === "boolean" && termReload(svc.terminal)) return;
    payload = p;
    const c = p.clock || {};
    if (num(c.rate) && c.rate >= 0 && c.rate <= 10000 && num(c.real) && num(c.virtual) &&
        Math.abs(c.virtual) < 8e15 && Math.abs(c.real) < 8e15) {
      anchor = { rate: c.rate, real: c.real, virtual: c.virtual };
    }
    const b = p.board && typeof p.board === "object" ? p.board : null;
    const now = nowMs();
    const st = p.state && typeof p.state === "object" ? p.state : {};
    guarded("theme", () => applyTheme(svc && svc.theme));
    guarded("page", () => applyPage(svc && svc.page));
    guarded("settings", () => renderSettings(svc));   // the pop-up's controls (settings stage S3)
    guarded("daylight", () => dayHear(b));    // before all that draws it: the strip, the view, the halls
    guarded("guild jobs", () => gjHear(b));
    guarded("strip", () => renderStrip(Object.assign({}, p, { state: st, service: svc || {} }), b));
    guarded("readouts", () => renderReadouts(b, svc));   // the balance and the ship band (stage 6b-C), before the view's fit
    guarded("switcher", () => renderSwitcher(b));
    guarded("alerts", () => renderAlerts(b));
    guarded("stats", () => renderStats(svc));   // the row split or not (T658 stage S3), before the view's fit
    guarded("feed", () => renderFeed(Array.isArray(st.feed) ? st.feed : [], svc));   // before the view: it is fitted to what is left
    guarded("plan note", () => renderPlanNote(b));
    guarded("view", () => renderView(b));
    guarded("panel", () => renderPanel(b));
    guarded("picker", () => renderPicker(b));   // stage P4b: the ore table, the chooser, the Picked part
    guarded("terminal", termHint);     // stage 4b-D: the caution follows the game and the ship
    guarded("clock", () => renderClock(now));
    tick0(now);
    afterRedraw();
  }

  function tick0(now) {                // the live texts at once, not a second later
    for (const list of [lives.strip, lives.alerts, lives.panel]) for (const f of list) guarded("tick", () => f(now));
    for (const blk of host.blocks.values()) for (const f of blk.live) guarded("tick", () => f(now));
  }
  // [alone: kit]
  function timeText(ms) {              // "8:39 AM", or a dash for a time that cannot be shown
    return num(ms) && Math.abs(ms) < 8e15 ? TIME.format(new Date(ms)) : "–";
  }
  // [alone: end]

  // ---------------------------------------------------------------- the strip

  function renderStrip(p, b) {
    const st = p.state, svc = p.service;
    const replay = svc.mode === "replay" && svc.replay;
    if (replay) setText(ui.replay, "Replay " + svc.replay.speed + "×" + (svc.replay.done ? ", ended" : ""));
    show(ui.replay, !!replay);

    const s = b && b.strip;
    lives.strip = [];
    // Every text of the strip may end in an ellipsis in a crowded strip (style.css, "No strip text
    // paints past its box"): the whole text is its title.
    if (s) {
      setTip(ui.state, s.state);
      const tone = s.tone;
      setClass(ui.state, "state" + (tone === "live" ? " state--live" : tone === "quantum" ? " state--quantum" : tone === "off" ? " state--off" : ""));
      setClass(ui.stateBox, "si si--state" + (tone === "bad" ? " si--bad" : ""));
      const se = s.session || {};
      setTip(ui.sessionK, se.label || "Session");
      if (num(se.since_ms)) {
        const since = se.since_ms;
        if (ui.session.title) ui.session.title = "";
        lives.strip.push((now) => setText(ui.session, hm(now - since)));
      } else {
        setTip(ui.session, se.text || "–");
      }
      setTip(ui.loc, (s.where && s.where.text) || "–");
      setTip(ui.ship, (s.ship && s.ship.text) || "–");
    } else {
      setTip(ui.state, "Connected");
      setClass(ui.state, "state");
      setClass(ui.stateBox, "si si--state");
      setTip(ui.session, "–");
      setTip(ui.loc, "–");
      setTip(ui.ship, "–");
    }
    lives.strip.push(dayWord);

    const pf = st.preflight || {};
    const off = pf.off === true;              // T207: joysticks.expected is empty, the check is off
    const ok = off ? null : pf.ok;            // a quiet word, never the green Pass nor the red Fail
    const differs = ok === true && pf.order === "differs";
    show(ui.sticksNote, differs);
    const sticksKey = off ? "off" : String(ok);
    if (ui.sticks.dataset.key !== sticksKey) {
      ui.sticks.dataset.key = sticksKey;
      ui.sticks.textContent = "";
      if (off) { ui.sticks.append("Off"); }
      else if (ok === true) { ui.sticks.append(icon("check"), "Pass"); }
      else if (ok === false) { ui.sticks.append(icon("x"), "Fail"); }
      else { ui.sticks.append("–"); }
      setClass(ui.sticks, "sticks" + (ok === true ? " sticks--ok" : ok === false ? "" : " sticks--none"));
      setClass(ui.sticksBox, "si si--sticks" + (ok === false ? " si--bad" : ""));
    }
  }

  // ---------------------------------------------------------------- the ship band and the balance (stage 6b-C)

  /* board.readouts (dashboard/STATE.md, "`readouts`"): the game's telemetry stream, worded by the
     service. The balance is one more cell of the strip; the band is a row of its own under the
     strip, there only while readouts.ship is an object. Everything is drawn from the block's own
     strings and formatted nothing again: a value that is not of the form STATE.md gives is a dash,
     a block that is not an object is no block. Outside the game world (view.rule "no_game" or
     "menu": no game, the game starting, the main menu) the block is left-over data and nothing of
     it is drawn (review T048; a session the log has ended is "no_game" too, rules.py). The block is
     redrawn only when it differs from the last one drawn (compared as JSON), cell by cell with the nodes kept, so a speed that changes every second does
     not rebuild the row; nothing here runs on the tick. QT's row in the H2 cell (stage 6b-D) is
     made with the cells and only shown or hidden. The MODE cell (stage M3) is the band's first,
     always drawn while the band is: the block's word, or the dimmed dash. The key at the band's end
     says only "No new readings", with the triangle, while the block is stale; the block's `verified`
     is not drawn (T221, DECISIONS VW-10: the page shows what things do, never whether they were
     checked in a ship). Since M3's rework
     (the user's choice) two cells hold two rows each, in the H2 cell's
     form: Flight is a row under MODE in the first cell, and VTOL a row under Gear, shown and hidden
     as QT's is, so the band keeps the line counts it had before MODE came. A row (`rd__row`, a span
     with display: contents) takes its own tone class, never its cell's. The band is drawn before the view, whose
     fit then measures the region with it, and the view region's ResizeObserver fits the view again
     when the band wraps. The stylesheet hides the band under the "no connection" banner. */
  const RO_OFF_RULES = new Set(["no_game", "menu"]);
  const RO_FIGURE = /^\d{1,3}(?:,\d{3}){0,5}$/;       // "48", "1,236", "999,999,999,999"
  const RO_PERCENT = /^\d{1,3}%$/;                     // "99%"
  const RO_WORD_MAX = 24;                              // the block's words ("Decoupled", "m/s", "Main", "SCM/GUN") are short
  const RO_KEY_STALE = "No new readings";
  const RO_DASH = "–";
  const roUi = { bal: $("b-bal"), balV: $("s-bal"), band: $("band") };
  roUi.balK = roUi.bal.querySelector(".si__k");        // the cell's key: "aUEC", or the hand-over's (roBalKey)
  roUi.balCut = h("span", "si__cut", "CUT SHORT");     // the hand-over key's two words, made once
  let roDrawn;                                         // the JSON of the block last drawn (none yet: undefined)
  let roCells = null;                                  // the band's cells, made once and kept

  // [alone: kit]
  function roObj(v) {
    return !!v && typeof v === "object" && !Array.isArray(v);
  }
  // [alone: end]
  function roWord(v) {
    return typeof v === "string" && v.length > 0 && v.length <= RO_WORD_MAX ? v : null;
  }
  function roForm(v, form) {
    return typeof v === "string" && form.test(v) ? v : null;
  }
  function roTone(tone) {
    return tone === "warn" ? " rd--warn" : tone === "bad" ? " rd--bad" : "";
  }
  /* An icon shown or not: an <svg> has no `hidden` property, so the attribute itself. */
  function roShow(el, on) {
    if (el.hasAttribute("hidden") === on) el.toggleAttribute("hidden", !on);
  }
  /* A value's text, or a dimmed dash. */
  function roValue(box, node, text) {
    setText(node, text || RO_DASH);
    box.classList.toggle("rd__v--none", !text);
  }

  /* The hand-over (T539 stage K2: PLAN §5.8 part 5, the
     user's yes of Dec 9): while the game runs and no live balance is drawn (the game starting, the
     main menu, a stream that is off or has not sent it yet), the strip's aUEC cell carries the last
     known balance from the payload's top-level `last`, one step down from live text (`si--last`),
     its time in the key: "aUEC · 1:11 PM", or "aUEC · CUT SHORT 1:11 PM" when the recording was cut
     short. Only a figure of RO_FIGURE's form with a time of 1 to RO_WORD_MAX characters is drawn: a
     value with no time of its own could be read as the current one. With no game there is no cell
     (the idle view's "Last known" block has the figure), and never two figures: the live balance
     takes the cell over in place, the key back to "aUEC". */
  function roHandOver(b, v) {
    if (!v || v.rule === "no_game") return null;
    const last = roObj(b.last) ? b.last : null;
    const bal = last && roObj(last.balance) ? last.balance : null;
    const text = bal ? roForm(bal.text, RO_FIGURE) : null;
    const asOf = bal ? roWord(bal.as_of) : null;
    return text && asOf ? { text: text, as_of: asOf, cut: last.cut_short === true } : null;
  }
  function roBalKey(hand) {
    const k = roUi.balK;
    if (!hand) {
      if (k.childNodes.length !== 1 || k.textContent !== "aUEC") k.textContent = "aUEC";
      k.removeAttribute("title");
      return;
    }
    k.replaceChildren("aUEC · ", ...(hand.cut ? [roUi.balCut, " "] : []), hand.as_of);
    k.title = "aUEC, last known " + (hand.cut ? "(cut short) " : "") + hand.as_of;
  }

  function renderReadouts(b, svc) {
    const v = b && roObj(b.view) ? b.view : null;
    const block = b && roObj(b.readouts) && !(v && RO_OFF_RULES.has(v.rule)) ? b.readouts : null;
    const stale = !!block && block.stale === true;
    const hasBal = !!block && block.balance !== null && block.balance !== undefined;
    const hand = hasBal ? null : roHandOver(b, v);     // the last known balance while no live one is drawn
    // plan T693 stage B3b-2: the FFB row under LAMP, from service.ffb (ffbOf), part of the redraw key
    const ff = ffbOf(svc);
    const ffRow = ff ? { word: ff.word, kind: ff.kind } : null;
    const json = JSON.stringify([block, hand, ffRow]);
    if (json === roDrawn) return;
    if (hasBal) roValue(roUi.balV, roUi.balV, roForm(block.balance, RO_FIGURE));
    else if (hand) roValue(roUi.balV, roUi.balV, hand.text);
    roBalKey(hand);
    roUi.bal.classList.toggle("si--last", !!hand);
    roUi.bal.classList.toggle("is-stale", hasBal && stale);
    show(roUi.bal, hasBal || !!hand);
    const ship = block && roObj(block.ship) ? block.ship : null;
    if (ship) drawBand(ship, block, stale, ffRow);
    roUi.band.classList.toggle("is-stale", !!ship && stale);
    show(roUi.band, !!ship);
    roDrawn = json;                                    // last: a draw that throws is tried again with the next message
  }

  /* 5.0's fields in the band (plan T1009 stage B4, design T1012 D2, option A), drawn only from the
     block's keys of the SDK path: `ship.fight` (the shields and the hull), `ship.law` (the armistice,
     the CrimeStat) and `mode.spooling`. Without them (the `own` path, 4.10) the band is the one it was,
     node for node: every node made here is put into the band only while its key is there and taken out
     with it. No number is made into a word here: a percent, a face's letter, a tone are the block's. */

  /* The fight cell, right after MODE: the shields over the hull in the H2 cell's form (key, meter,
     percent), and the one cell that Decoy and Noise share while it is drawn (`cm`). */
  function fightCell() {
    const gauge = (key) => {
      const g = { meter: meter(0, "meter--live"), v: h("b", "rd__v rd__v--num"), more: [] };
      g.row = h("span", "rd__row", h("span", "rd__k", key), g.meter, g.v);
      return g;
    };
    const f = { shd: gauge("Shld"), hull: gauge("Hull"), decoys: h("b", "rd__v rd__v--num"), noise: h("b", "rd__v rd__v--num") };
    f.cell = h("span", "rd rd--fight", f.shd.row, f.hull.row);
    f.cm = h("span", "rd rd--cm", h("span", "rd__k", "Decoy"), f.decoys, h("span", "rd__k", "Noise"), f.noise);
    return f;
  }

  /* The faces' mark: a bar a face (front on top, back at the bottom, left, right), each as long as its
     face is full, in the face's own tone; with two faces the front's and the back's alone. */
  function facesMark(faces) {
    const by = new Map(faces.filter(roObj).map((f) => [f.k, f]));
    const q = h("span", "qd" + (faces.length === 2 ? " qd--two" : ""));
    for (const k of ["F", "B", "L", "R"]) {
      const f = by.get(k) || {}, bar = h("b");
      bar.style.setProperty("--v", String(num(f.fill) ? Math.max(0, Math.min(1, f.fill)) : 0));
      q.append(h("i", "qd__" + k.toLowerCase() + (f.tone === "warn" ? " qd--warn" : f.tone === "bad" ? " qd--bad" : ""), bar));
    }
    return q;
  }

  /* The fight cell and the shared count cell, or today's cells when the block has no `fight`. "?" is a
     value the game should send here and did not (the hull then has no meter); no shields message at all
     is no SHLD row. The shields' percent takes their own tone only (red when they are down), never a
     face's: the weakest face is named beside the mark, in its tone. */
  function fightDraw(c, sh) {
    const fight = roObj(sh.fight) ? sh.fight : null;
    if (!fight) {
      if (c.fight && c.fight.cell.parentNode) {
        c.fight.cell.remove();
        c.fight.cm.replaceWith(c.decoys.cell, c.noise.cell);
      }
      return;
    }
    const f = c.fight || (c.fight = fightCell());
    if (!f.cell.parentNode) {
      c.mode.cell.after(f.cell);
      c.noise.cell.remove();
      c.decoys.cell.replaceWith(f.cm);
    }
    const draw = (g, o) => {
      const text = roWord(o.text);
      setClass(g.row, "rd__row" + (text ? roTone(o.tone) : ""));
      const fill = String(num(o.fill) ? Math.max(0, Math.min(1, o.fill)) : 0);
      if (g.meter.style.getPropertyValue("--v") !== fill) g.meter.style.setProperty("--v", fill);
      setText(g.v, text || "?");
      g.v.classList.toggle("rd__v--none", !text);
      return !!text;
    };
    const shd = roObj(fight.shields) ? fight.shields : null;
    show(f.shd.row, !!shd);
    for (const n of f.shd.more.splice(0)) n.remove();
    if (shd) {
      draw(f.shd, shd);
      if (Array.isArray(shd.faces) && shd.faces.length > 1) f.shd.more.push(facesMark(shd.faces));
      const low = roObj(shd.low) ? roWord(shd.low.text) : null;
      if (low) f.shd.more.push(h("span", "qd-low" + (shd.low.tone === "warn" ? " qd-low--warn" : shd.low.tone === "bad" ? " qd-low--bad" : ""), low));
      f.shd.row.append(...f.shd.more);
    }
    show(f.hull.meter, draw(f.hull, roObj(fight.hull) ? fight.hull : {}));
    roValue(f.decoys, f.decoys, roForm(sh.decoys, RO_FIGURE));
    roValue(f.noise, f.noise, roForm(sh.noise, RO_FIGURE));
  }

  /* The law marks, a row under Speed there only while one of them is: the armistice, a lamp in the
     power lamps' form, and the CrimeStat. */
  function bandLaw(c, o) {
    const law = roObj(o) ? o : {};
    const lamp = law.armistice === true ? h("span", "lamp", "Armistice") : null;
    const cs = bandCs(law.crime);
    if (c.law) c.law.remove();
    c.law = lamp || cs ? h("span", "rd__row", h("span", "rd__k", "Law"), h("span", "rd__law", lamp, cs)) : null;
    setClass(c.speed.cell, c.law ? "rd rd--speed rd--two" : "rd rd--speed");
    if (c.law) c.speed.cell.append(c.law);
  }

  /* The CrimeStat's mark: the octagon in red, or the triangle in amber, and its words. */
  function bandCs(crime) {
    const text = roObj(crime) ? roWord(crime.text) : null;
    const bad = !!text && crime.tone === "bad";
    return text ? h("span", "cs cs--" + (bad ? "bad" : "warn"), icon(bad ? "stop" : "warn"), text) : null;
  }

  /* While the ship still spools into the master mode, that part of MODE's word (drawn just before, as
     the block has it) is amber with the triangle, and the cell's title says so; else neither. */
  function bandSpool(c, o) {
    const mode = roObj(o) ? o : {};
    const text = roWord(mode.text), master = roWord(mode.master);
    const spools = mode.spooling === true && !!text && !!master && text.startsWith(master);
    if (c.spool) c.spool.remove();
    c.spool = spools ? h("span", "rd__sp", icon("warn"), master) : null;
    if (spools) {
      c.mode.v.prepend(c.spool);
      setText(c.mode.t, text.slice(master.length));
      c.mode.cell.title = "Spooling into " + master;
    } else {
      c.mode.cell.removeAttribute("title");
    }
  }

  /* Two rows more (plan T1049 stage EP2), each from a key of the block's: DOORS under Lights' word and IFCS
     under Pwr's lamps, in the two-row cell form, the cell in that form only while its row is shown. makeBand
     makes both rows once; a row goes into its cell with the first block that has its key, null or not, and
     stays: after that it is only shown, hidden and worded again. A block without the two keys (the `own`
     path, an older service) so keeps the band it had, node for node. The words are the block's own. */

  /* DOORS, shown while `doors` is an object: its word, amber with the triangle on the row alone at `warn`;
     "?", dimmed, for a word the service could not make. Closed and locked is a null `doors`: no row. */
  function bandDoors(c, o) {
    const r = c.doors, on = roObj(o), text = on ? roWord(o.text) : null;
    const warn = !!text && o.tone === "warn";
    if (o !== undefined && !r.cell.parentNode) c.lights.cell.append(r.cell);
    setClass(r.cell, "rd__row rd--doors" + (warn ? roTone("warn") : ""));
    roShow(r.icon, warn);
    setText(r.t, text || "?");
    r.v.classList.toggle("rd__v--none", !text);
    show(r.cell, on);
  }

  /* IFCS: the list's first two entries as lamps in Pwr's form, an entry with no label left out, and no row
     with none left. Lit is in effect now, unlit not; a state that is neither is the label with "?", dimmed,
     with no square. Never a tone: an assist that is off is a state, not a fault. */
  function bandIfcs(c, o) {
    const r = c.ifcs;
    const list = Array.isArray(o) ? o.slice(0, r.lamp.length).filter((x) => roObj(x) && roWord(x.label)) : [];
    if (o !== undefined && !r.row.parentNode) c.pwr.cell.append(r.row);
    r.lamp.forEach((n, i) => {
      const x = list[i], known = !!x && (x.state === "on" || x.state === "off");
      show(n, !!x);
      if (!x) return;
      setText(n, known ? x.label : x.label + " ?");
      setClass(n, x.state === "on" ? "lamp" : known ? "lamp lamp--off" : "lamp lamp--q");
    });
    show(r.row, list.length > 0);
    setClass(c.pwr.cell, list.length ? "rd rd--pwr rd--two" : "rd rd--pwr");
  }

  function makeBand() {
    const cell = (cls, key, ...kids) => h("span", "rd " + cls, h("span", "rd__k", key), ...kids);
    // a word cell: its label, then its value (the triangle, then the text), then any rows under it
    const word = (cls, key, ...rows) => {
      const c = { icon: icon("warn"), t: h("span", "rd__t") };
      c.v = h("b", "rd__v", c.icon, c.t);
      c.cell = cell(cls, key, c.v, ...rows);
      return c;
    };
    // a word as a row under another cell's (M3's rework): a span with display: contents, so its label
    // and value take that cell's two columns (the H2/QT form); `c.cell` is the row, the element that
    // takes its tone and is shown or hidden
    const row = (cls, key) => {
      const c = { icon: icon("warn"), t: h("span", "rd__t"), row: true };
      c.v = h("b", "rd__v", c.icon, c.t);
      c.cell = h("span", "rd__row " + cls, h("span", "rd__k", key), c.v);
      return c;
    };
    const figure = (cls, key) => {
      const c = { v: h("b", "rd__v rd__v--num") };
      c.t = c.v;
      c.cell = cell(cls, key, c.v);
      return c;
    };
    const c = {};
    // MODE (stage M3), the first cell: its word on the first row, never toned and never with the
    // triangle (a mode is never a fault) but while the ship spools into it (bandSpool); Flight on the
    // second row, with its own tone and triangle
    // (M3's rework: Flight's own cell went, so that MODE costs the band no line)
    c.mode = { t: h("span", "rd__t") };
    c.mode.v = h("b", "rd__v", c.mode.t);
    c.flight = row("rd--flight", "Flight");
    c.mode.cell = cell("rd--mode", "Mode", c.mode.v, c.flight.cell);
    // H2, and QT stacked under it in the same cell and the same columns: QT's row (`c.qt.cell`, the
    // element that takes its tone) is made here with the rest and only shown or hidden
    c.fuel = { meter: meter(0, "meter--live"), v: h("b", "rd__v rd__v--num") };
    c.qt = { meter: meter(0, "meter--live"), v: h("b", "rd__v rd__v--num") };
    c.qt.cell = h("span", "rd__qt", h("span", "rd__k", "QT"), c.qt.meter, c.qt.v);
    c.fuel.cell = cell("rd--h2", "H2", c.fuel.meter, c.fuel.v, c.qt.cell);
    c.speed = { n: h("span", "rd__n"), u: h("span", "rd__u") };
    c.speed.v = h("b", "rd__v rd__v--num", c.speed.n, c.speed.u);
    c.speed.cell = cell("rd--speed", "Speed", c.speed.v);
    // Gear, and VTOL on a row under it (M3's rework, design AB), there only on a VTOL ship: hidden, the
    // cell is Gear alone, as wide as it was as a cell of one word
    c.vtol = row("rd--vtol", "VTOL");
    c.gear = word("rd--gear", "Gear", c.vtol.cell);
    c.lights = word("rd--lights", "Lights");
    c.doors = row("rd--doors", "Doors");               // under Lights' word, put in by bandDoors
    // FFB on a row under LAMP (plan T693 stage B3b-2, form A), there only while service.ffb is: hidden, the
    // cell is LAMP alone, as wide as before. Not a reading of the stream: the band's stale look leaves it alone.
    c.ffb = ffbWord("b");
    c.ffb.row = h("span", "rd__row rd--ffbrow", h("span", "rd__k", "FFB"), c.ffb.el);
    c.lamp = word("rd--lamp", "LAMP", c.ffb.row);
    c.pwr = { lamp: [0, 1, 2, 3].map(() => h("span", "lamp lamp--off")), dash: h("b", "rd__v rd__v--none", RO_DASH) };
    c.pwr.lamps = h("span", "lamps", c.pwr.lamp);
    c.pwr.cell = cell("rd--pwr", "Pwr", c.pwr.lamps, c.pwr.dash);
    c.ifcs = { lamp: [0, 1].map(() => h("span", "lamp lamp--off")) };      // under Pwr's lamps, put in by bandIfcs
    c.ifcs.row = h("span", "rd__row rd--ifcs", h("span", "rd__k", "IFCS"), h("span", "lamps", c.ifcs.lamp));
    c.decoys = figure("rd--decoys", "Decoy");
    c.noise = figure("rd--noise", "Noise");
    c.key = { warn: icon("warn"), t: h("span", "rd__k", RO_KEY_STALE) };
    c.key.cell = h("span", "rd rd--key", c.key.warn, c.key.t);
    c.key.cell.title = RO_KEY_STALE;
    roUi.band.append(c.mode.cell, c.fuel.cell, c.speed.cell, c.gear.cell,
                     c.lights.cell, c.lamp.cell, c.pwr.cell, c.decoys.cell, c.noise.cell, c.key.cell);
    return c;
  }

  /* A fuel row: the segmented meter and the percentage, amber or red on both; `cls` is the class of
     the element that takes the tone (the H2 cell, or QT's row in it). A "0%" is an empty tank, drawn
     like any other percentage (QT's was a dash until Dec 19, 2026, while a 0 was not sent on). */
  function drawGauge(g, cls, o) {
    const f = roObj(o) ? o : {};
    const text = roForm(f.text, RO_PERCENT);
    setClass(g.cell, cls + (text ? roTone(f.tone) : ""));
    const fill = String(text && num(f.fill) ? Math.max(0, Math.min(1, f.fill)) : 0);
    if (g.meter.style.getPropertyValue("--v") !== fill) g.meter.style.setProperty("--v", fill);
    roValue(g.v, g.v, text);
  }

  /* A word, a cell's or a row's (`c.row`): the tone goes on its own element, so a row's amber never
     reaches its cell's word, nor the cell's tone the row's. */
  function drawWord(c, base, o, mark) {
    const text = roObj(o) ? roWord(o.text) : null;
    setClass(c.cell, (c.row ? "rd__row " : "rd ") + base + (text ? roTone(o.tone) : ""));
    roShow(c.icon, !!text && mark && o.tone === "warn");
    roValue(c.v, c.t, text);
  }

  function drawBand(sh, block, stale, ffRow) {
    if (!roCells) roCells = makeBand();
    const c = roCells;
    // MODE: the block's word as it is ("SCM/GUN", "MINING", "NAV"), or the dimmed dash when it has
    // none; no tone but the spooling master's, whatever the block says
    roValue(c.mode.v, c.mode.t, roObj(sh.mode) ? roWord(sh.mode.text) : null);
    bandSpool(c, sh.mode);
    // H2, then QT under it in the same form: QT has no row when the block has none (4.10's stream
    // sends no quantum fuel); an empty tank is the block's "0%" in red, as H2's is
    drawGauge(c.fuel, "rd rd--h2", sh.fuel);
    show(c.qt.cell, sh.qt_fuel !== null && sh.qt_fuel !== undefined);
    drawGauge(c.qt, "rd__qt", sh.qt_fuel);
    // Speed and its unit, smaller; a dash and no unit when not known (a quantum jump)
    const sp = roObj(sh.speed) ? sh.speed : {};
    const stext = roForm(sp.text, RO_FIGURE);
    const unit = stext ? roWord(sp.unit) : null;
    roValue(c.speed.v, c.speed.n, stext);
    setText(c.speed.u, unit || "");
    show(c.speed.u, !!unit);
    // Gear, VTOL's row under it (none when the block has no VTOL), Flight's row under MODE (the
    // triangle when amber)
    drawWord(c.gear, "rd--gear", sh.gear, false);
    show(c.vtol.cell, sh.vtol !== null && sh.vtol !== undefined);
    drawWord(c.vtol, "rd--vtol", sh.vtol, false);
    drawWord(c.flight, "rd--flight", sh.flight, true);
    // Lights and LAMP, shown as Flight is, with no tone: neither "On" nor "Off" is a warning. Lights'
    // cell takes the two-row form only while the DOORS row is there
    drawWord(c.lights, roObj(sh.doors) ? "rd--lights rd--two" : "rd--lights", sh.lights, false);
    bandDoors(c, sh.doors);
    // LAMP's cell takes the two-row form only while the FFB row is there
    drawWord(c.lamp, ffRow ? "rd--lamp rd--two" : "rd--lamp", sh.lamp, false);
    show(c.ffb.row, !!ffRow);
    if (ffRow) ffbDrawWord(c.ffb, ffRow);
    // Power: four lamps, or a dash when the list is not four lamps
    const pw = sh.power;
    const lamps = Array.isArray(pw) && pw.length === 4 && pw.every((x) => roObj(x) && roWord(x.label));
    show(c.pwr.lamps, lamps);
    show(c.pwr.dash, !lamps);
    if (lamps) {
      pw.forEach((x, i) => {
        setText(c.pwr.lamp[i], x.label);
        setClass(c.pwr.lamp[i], x.on === true ? "lamp" : "lamp lamp--off");
      });
    }
    bandIfcs(c, sh.ifcs);
    roValue(c.decoys.v, c.decoys.t, roForm(sh.decoys, RO_FIGURE));
    roValue(c.noise.v, c.noise.t, roForm(sh.noise, RO_FIGURE));
    // 5.0's parts (stage B4), each only while its key is there: the shields and the hull after MODE with
    // Decoy and Noise in one cell, and the law's row under Speed
    fightDraw(c, sh);
    bandLaw(c, sh.law);
    // The key: "No new readings" with the triangle while stale, else none (the line then ends at its
    // last cell); the block's `verified` is never drawn (T221)
    show(c.key.cell, stale);
  }

  // ---------------------------------------------------------------- the switcher

  function renderSwitcher(b) {
    const v = b ? b.view : null;
    const ref = !!v && v.name === "reference";
    const picked = !!v && v.picked && !ref;
    ui.swLive.setAttribute("aria-pressed", String(!!v && !ref && !picked));
    ui.swRig.setAttribute("aria-pressed", String(ref));
    ui.swLive.title = picked ? "Back to Live: let the dashboard choose the view again" : ref ? "Back to the live views" : "The dashboard chooses the view";
    show(ui.pickbar, picked);
    if (picked) {
      setText(ui.pickbarView, VIEW_LABEL[v.name] || v.name);
      setText(ui.pickbarWhy, v.auto === v.name ? "Live would show the same view" : "Live would show " + (VIEW_LABEL[v.auto] || v.auto));
    }
  }

  // ---------------------------------------------------------------- alerts (board.alerts only)

  /* The x of a box (plan DX §5.8, DECISIONS PG-20; the look: the design's option A): the
     page's #i-x in a 44 px hit area, the last child of the box it closes. The toast's x hides the toast
     (the page's own box). An alert's and the plan note's x ask the service to dismiss the box by the key
     it was sent with (dismissX): the box goes when a message without it arrives, so the page hides
     nothing by itself, keeps no list and makes no key. */
  function dismissButton(label, onClick) {
    const b = h("button", "dismiss", icon("x"));
    b.type = "button";
    b.setAttribute("aria-label", label);
    b.title = "Dismiss";
    b.addEventListener("click", onClick);
    return b;
  }
  /* One request per click, through change() (one change at a time, the second click of a double click
     ignored, a refusal said in the toast). A pointer click (`detail` above 0) less than MOVED_MS after
     the box was drawn anew (`drawnAt()`) sends nothing and says nothing: the box moved there under the
     pointer, and there is no undo (PG-20). A key press (`detail` 0) is taken. */
  function dismissX(label, key, what, drawnAt) {
    const b = dismissButton(label, (e) => {
      if (e.detail > 0 && moved(drawnAt())) return;
      change("/api/dismiss", { key: key() }, b, what, null, e);
    });
    return b;
  }
  let alertsAt = 0;                    // when renderAlerts last rebuilt the band (Date.now()): the x's guard
  let alertShape = null;               // the drawn alerts without their texts, as JSON
  let alertNow = [];                   // the newest alerts: what the drawn boxes' texts are written from
  let alertTexts = [];                 // the writers of those texts

  function renderAlerts(b) {
    let items = (b && b.alerts) || [];
    if (HIDE_ALERT_THE_VIEW_SHOWS && b && b.view.name === "preflight" && b.model && b.model.verdict === "fail") {
      // The Preflight view is that alert drawn in full: the same words twice would only push it down.
      items = items.filter((a) => a.kind !== "Preflight failed");
    }
    items = Array.isArray(items) ? items.filter((a) => a && typeof a === "object") : [];
    const key = JSON.stringify(items);
    if (ui.alerts.dataset.key === key) return;
    ui.alerts.dataset.key = key;
    alertNow = items;
    // A stream alert's text holds a reading that can change every second (plan T1049 5.4). With nothing but texts
    // different they are written in place: no box is drawn anew under the pointer, so a click on an x in between is
    // taken, unless a text that took or gave up a line moved the boxes.
    const shape = JSON.stringify(items.map((a) => Object.assign({}, a, { text: !!a.text })));
    if (shape === alertShape) {
      const high = ui.alerts.offsetHeight;
      for (const put of alertTexts) put();
      if (ui.alerts.offsetHeight !== high) alertsAt = Date.now();
      return;
    }
    alertShape = shape;
    alertsAt = Date.now();             // past the returns above: an unchanged band does not start the guard again
    ui.alerts.textContent = "";
    lives.alerts = [];
    alertTexts = [];
    // The band is capped (the board sends the most severe first): past ALERTS_SHOWN the rest are
    // one "+N more" line, so the view keeps the room its main figures need.
    const rest = items.length > ALERTS_SHOWN ? items.slice(ALERTS_SHOWN - 1) : [];
    if (rest.length) items = items.slice(0, ALERTS_SHOWN - 1);
    const kind = (a) => h("span", "alert__kind", a.kind || "", num(a.t_ms) ? h("span", "alert__at num", timeText(a.t_ms)) : null);
    // each drawn alert the service sent a key with has its x; "+N more" never has one (PG-20)
    const xOf = (a) => typeof a.key === "string" && a.key
      ? dismissX("Dismiss: " + (a.title === null || a.title === undefined ? "" : String(a.title)), () => a.key, "The alert", () => alertsAt)
      : null;
    items.forEach((a, i) => {
      const tone = a.level === "bad" ? "bad" : a.level === "ok" ? "ok" : "warn";
      const ic = tone === "bad" ? "stop" : tone === "ok" ? "ok" : "warn";
      if (i >= FULL_ALERTS) {
        const line = h("div", "alert alert--" + tone + " alert--line",
                       icon(ic, "alert__icon"), kind(a), t("b", "alert__title", a.title), xOf(a));
        line.setAttribute("role", "alert");
        line.dataset.id = a.id;
        ui.alerts.appendChild(line);
        return;
      }
      const text = t("span", "alert__text", a.text, 2);
      const body = h("div", "alert__body", kind(a), t("b", "alert__title", a.title, 2));
      if (num(a.since_ms)) {
        // The hangar queue: the page counts the wait up; the text has the estimate.
        const wait = h("span", "alert__text alert__wait num");
        const since = a.since_ms;
        const put = (now) => setText(wait, "Waiting " + minSec(now - since) + "." + (alertNow[i].text ? " " + alertNow[i].text : ""));
        body.appendChild(wait);
        lives.alerts.push(put);
        alertTexts.push(() => put(nowMs()));
      } else if (a.text) {
        body.appendChild(text);
        alertTexts.push(() => setTip(text, alertNow[i].text));
      }
      const box = h("div", "alert alert--" + tone, icon(ic, "alert__icon"), body, a.do ? t("p", "alert__do", a.do, 3) : null, xOf(a));
      box.setAttribute("role", "alert");
      box.dataset.id = a.id;
      ui.alerts.appendChild(box);
    });
    if (rest.length) {
      const tone = rest.some((a) => a.level === "bad") ? "bad" : rest.every((a) => a.level === "ok") ? "ok" : "warn";
      const kinds = Array.from(new Set(rest.map((a) => a.kind || a.title || ""))).filter(Boolean).join(" · ");
      const more = h("div", "alert alert--" + tone + " alert--line alert--more", icon(tone === "bad" ? "stop" : tone === "ok" ? "ok" : "warn", "alert__icon"),
                     h("span", "alert__kind", "+" + rest.length + " more"), t("b", "alert__title", kinds));
      more.setAttribute("role", "alert");
      ui.alerts.appendChild(more);
    }
    ui.app.classList.toggle("has-alerts", items.length + rest.length > 0);
  }

  // ---------------------------------------------------------------- the view host (blocks)

  const host = { name: null, blocks: new Map(), sig: "" };

  // [alone: kit]
  /* A block: key, classes, data (compared as JSON), and a builder `(data, live) -> node`; the
     builder pushes tick functions onto `live`. */
  function B(key, cls, data, build) {
    return { key: key, cls: cls, data: data, build: build };
  }
  // [alone: end]

  function renderView(b) {
    if (!b) {
      return;
    }
    const v = b.view || { name: "now" };
    const name = RENDERERS[v.name] ? v.name : "now";
    const m = b.model && b.model.view === v.name ? b.model : { view: v.name, unavailable: true };
    if (host.name !== name) {
      host.name = name;
      host.blocks.clear();
      ui.host.textContent = "";
      ui.host.className = "v v--" + name;
      ui.app.dataset.view = name;
      ui.view.setAttribute("aria-label", VIEW_LABEL[name] || name);
      ui.feed.classList.toggle("feed--short", SHORT_FEED.has(name));
      rig.shown = false;               // the rig reference opens afresh the next time it is drawn
    }
    try {
      drawBlocks(m.unavailable && name !== "reference" ? frameOnly(name) : freeBlocks(m, gjPut(name, m, dayPut(name, m, footHands(name, RENDERERS[name](m, b))))));
    } catch (err) {
      // A view that cannot be drawn says so, plainly, and the next message tries it afresh.
      guarded("view " + name, () => { throw err; });
      host.blocks.clear();
      ui.host.textContent = "";
      ui.host.appendChild(h("div", "blk vfail frame", h("p", "vfail__t", "This view could not be drawn"),
                            h("p", "vfail__sub", "The rest of the dashboard goes on. It tries again with the next update.")));
    }
    ui.host.classList.toggle("v--table", host.blocks.has("otab"));   // stage P4b: the table in Mining's place
    const wait = document.getElementById("view-wait");
    if (wait) wait.remove();
    ui.app.classList.toggle("is-fail", name === "preflight" && m.verdict === "fail");
    // The live texts (countdowns, count-ups) of the blocks just built are written before the fit: a
    // block is built with them empty, and Travel's count-up figure written after the fit made the view
    // 15 px taller than the fit had measured, with nothing to refit it (seen 2026-11-30, T032; on main
    // too, now and then, as the region's size did or did not change in the same frame).
    const now = nowMs();
    for (const blk of host.blocks.values()) for (const f of blk.live) guarded("tick", () => f(now));
    fit();
  }

  /* Stage P2 (KY-V16, KY-V17): on HANDS_FOOT_VIEWS the hands block is appended once, after the view's
     own blocks, never over a table in the view's place (`otab`) and never beside a `.ctl` of the view's. */
  function footHands(name, list) {
    if (!HANDS_FOOT_VIEWS.has(name) || !Array.isArray(list)) return list;
    if (list.some((d) => d && (d.key === "otab" || d.key === "ctl" || d.key === "hands"))) return list;
    const blk = handsHere();
    return blk ? list.concat([blk]) : list;
  }

  function drawBlocks(list) {
    const seen = new Set();
    let prev = null;
    for (const d of list) {
      if (!d) continue;
      seen.add(d.key);
      const json = JSON.stringify(d.data === undefined ? null : d.data) + "|" + d.cls;
      let blk = host.blocks.get(d.key);
      if (!blk || blk.json !== json) {
        const live = [];
        const node = d.build(d.data, live);
        node.classList.add("blk");
        if (d.cls) for (const c of d.cls.split(" ")) if (c) node.classList.add(c);
        node.dataset.key = d.key;
        if (blk) blk.node.replaceWith(node);
        blk = { node: node, json: json, live: live };
        host.blocks.set(d.key, blk);
      }
      const at = prev ? prev.nextSibling : ui.host.firstChild;
      if (at !== blk.node) ui.host.insertBefore(blk.node, at);
      prev = blk.node;
    }
    for (const [k, blk] of host.blocks) {
      if (!seen.has(k)) { blk.node.remove(); host.blocks.delete(k); }
    }
    const stray = ui.host.querySelector(":scope > .vfail");
    if (stray) stray.remove();
  }

  // ---------------------------------------------------------------- the daylight clock (plan T1108, stage P)
  /* board.daylight (dashboard/STATE.md, "`daylight`"): is it light on Nyx I where the user is, where they are heading and at
     their jobs, and until when. Two places draw it: the word in the strip's place cell (dayWord) and the panel, a block `day`
     that dayPut() adds to the five views' own. Every other place is the Daylight section's (`ds` below), which draws with the
     same functions; "All halls" in the panel opens it (dayAll).
     - One helper, dayHear(), reads each message into `dayNow`, a clean copy: a part of a wrong type is left out, and a wrong
       `turn_min`, no block or no game (RO_OFF_RULES) is null, which draws nothing.
     - **Time.** The service sends each place's next changes as absolute times; one pure function, dayLight(), turns them round
       by the planet's turn, so a page that slept, a clock that jumped and a lost service are right at the next tick. Minutes
       only, the floor of the time left. No request comes of it.
     - **What rebuilds.** The block's data holds what stands still (names, towns, jobs, how many halls, the trust, `ask`), so
       time never takes a button away under the pointer; the rest, the halls' names too, is written live from `dayNow` and
       `dayShown`, and changes no height. A bar and the half hours are drawn again only at a new minute or state.
     - **What gives way** (DAY_CUT): the halls, then the places after the large one, then the panel, before anything a view is for. */
  const DAY_VIEWS = new Map([["travel", ["dest"]], ["now", ["top", "health", "here", "mats", "con"]],   // it stands after the last of these
                             ["combat", null], ["mission", null], ["cargo", null]]);                    // a job's view: after its own blocks
  const DAY_CUT = Object.freeze({ hall: 7.6, place: 6.9, panel: 6.8 });
  // [alone: daylight]
  const DAY_ROWS = 8, DAY_HALLS = 3, DAY_HALLS_MAX = 60;   // places, the panel's halls, the halls read: at most
  const DAY_MIN = 60000, DAY_HALF_HOUR = 30 * DAY_MIN;
  const DAY_TURN = [1, 6000];                              // a turn in minutes that can be drawn
  const DAY_BEFORE = new Map([["sunset", "day"], ["dark", "dusk"], ["light", "dark"], ["sunrise", "dawn"]]);   // the state a change ends
  const DAY_AFTER = new Map([["sunset", "dusk"], ["dark", "dark"], ["light", "dawn"], ["sunrise", "day"]]);    // ... and the one it starts
  const DAY_SAY = new Map([["day", "Light"], ["dusk", "Getting dark"], ["dark", "Dark"], ["dawn", "Getting light"]]);
  const DAY_WHY = new Map([["heading", "Heading to"], ["here", "You are here"], ["job", "Job site"]]);
  // [alone: end]
  const DAY_ASK = new Map([["sunset", "Sun is down"], ["dark", "It is dark"], ["light", "It gets light"], ["sunrise", "Sun is up"]]);
  const DAY_UNKNOWN = "Its place on the planet is not known";
  let dayNow = null;                   // the newest message's block, clean, or null
  let dayShown = null;                 // the rows the panel draws, from the newest block: what its live writers read

  // [alone: daylight]
  function dayPlace(x) {               // a row's or a hall's clean copy, or null; its state null: not known
    if (!roObj(x) || !pkStr(x.name)) return null;
    const ch = [];
    for (const c of Array.isArray(x.changes) ? x.changes.slice(0, 8) : []) {
      if (Array.isArray(c) && DAY_AFTER.has(c[0]) && num(c[1]) && Math.abs(c[1]) < 8e15 && !ch.some((k) => k[0] === c[0])) ch.push([c[0], c[1]]);
    }
    ch.sort((a, b) => a[1] - b[1]);
    return { name: x.name, sub: pkStr(x.sub), state: ch.length && DAY_SAY.has(x.state) ? x.state : null, changes: ch };
  }
  // [alone: end]
  function dayClock(d) {               // a planet's clock (board.daylight's, or the guild jobs' own): its turn in ms, its trust; or null
    if (!roObj(d) || !num(d.turn_min) || d.turn_min < DAY_TURN[0] || d.turn_min > DAY_TURN[1]) return null;
    const t = roObj(d.trust) ? d.trust : {}, text = pkStr(t.text) || "", off = num(t.err_min) ? Math.round(t.err_min) + " min" : null;
    return {                           // `say`: the head's short form, for its line stands beside the buttons; the whole text is its title
      key: pkStr(d.key), body: pkStr(d.body), turn: Math.round(d.turn_min * DAY_MIN),
      trust: { text: text, say: off && t.state === "checked" ? "Checked, right to about " + off : off && t.state === "unchecked" ? "Not checked, up to " + off + " off" : text },
      unsure: t.state === "unchecked",
    };
  }
  function dayHear(b) {
    dayNow = null;
    const d = b && !(roObj(b.view) && RO_OFF_RULES.has(b.view.rule)) && roObj(b.daylight) ? b.daylight : null, c = dayClock(d);
    if (!c) return;
    const list = (xs, most, more) => (Array.isArray(xs) ? xs.map((x) => { const p = dayPlace(x); return p && more ? more(p, x) : p; }).filter(Boolean).slice(0, most) : []);
    const a = roObj(d.ask) && Array.isArray(d.ask.options) ? d.ask : null;
    dayNow = Object.assign(c, {
      panel: d.panel !== false,        // false: a body without guild halls, whose light the strip's word tells alone (plan T1144)
      rows: list(d.rows, DAY_ROWS, (p, x) => (DAY_WHY.has(x.why) ? Object.assign(p, { why: x.why, job: x.why === "job" ? pkStr(x.job) : null, ids: Array.isArray(x.contracts) ? x.contracts : [] }) : null)),
      halls: list(d.halls, DAY_HALLS_MAX),
      // [what was seen, when it was told or null], in the service's order
      ask: a ? Array.from(new Set(a.options.filter((k) => DAY_ASK.has(k))), (k) => [k, roObj(a.noted) && num(a.noted[k]) ? a.noted[k] : null]) : [],
    });
  }

  // [alone: daylight]
  /* A place's light at `now`: its state, and its changes with the times they next come at, in order. At the very ms of a
     change it has happened, and comes again a whole turn later. */
  function dayLight(p, now, turn) {
    if (!p.state) return { state: null, changes: [] };
    const ch = p.changes.map(([k, ms]) => [k, Math.round(now + ((((ms - now) % turn) + turn) % turn || turn))]).sort((a, b) => a[1] - b[1]);
    return { state: ch[0][0] === p.changes[0][0] ? p.state : DAY_BEFORE.get(ch[0][0]), changes: ch };
  }
  /* Near a pole a place may have only two of the four changes: sunrise and sunset (it never gets fully dark), or light and dark
     (never fully light); with one light for good, none. Its twilight goes neither to dark nor to light, and dusk turns to dawn
     there with no change to name: so the words, the mark and the bar say "Twilight" of all of it, whatever its state. */
  const dayGap = (l) => [["light", "dark"], ["sunrise", "sunset"]].some((two) => !l.changes.some((c) => two.includes(c[0])));
  const dayLook = (l) => ((l.state === "dusk" || l.state === "dawn") && dayGap(l) ? "twilight" : l.state);     // the mark's shape
  /* Its words: "Light, 48 min left", "Getting dark, 6 min", "Dark, light in 31 min", "Getting light, 4 min", "Light ?";
     "Twilight, 24 min" to the change that comes (dayGap). An unsure clock says "about"; under a minute both say "under 1 min".
     One light for good: "Always light", no minutes. */
  function dayWords(l, now, unsure) {
    if (!l.state) return { word: "Light", phrase: "?", text: "Light ?", pre: "", fig: "?", post: "" };
    if (l.always) return { word: DS_SAY.get(l.state), phrase: "", text: DS_SAY.get(l.state), pre: "", fig: "", post: "" };
    const n = Math.floor((l.changes[0][1] - now) / DAY_MIN), fig = String(Math.max(1, n)), word = dayLook(l) === "twilight" ? "Twilight" : DAY_SAY.get(l.state);
    const pre = [l.state === "dark" ? "light in" : "", n < 1 ? "under" : unsure ? "about" : ""].filter(Boolean).join(" ");
    const post = l.state === "day" ? "min left" : "min", phrase = (pre ? pre + " " : "") + fig + " " + post;
    return { word: word, phrase: phrase, text: word + ", " + phrase, pre: pre, fig: fig, post: post };
  }
  function dayTip(node, s) { if (node.title !== s) node.title = s; }

  // ---- the drawing: each part is { node, put(...) }, written again on the tick
  // a filled sun; a half sun with an arrow down, up, or none (dayGap); a crescent, outline only; not known: a dashed ring. The words say it too.
  // Each shape: a circle's radius or a path's line, and whether it is filled
  const DAY_HALF = ["M6.6 14.5a5.4 5.4 0 0 1 10.8 0Z", true], DAY_RAYS = ["M12 2.2v2.6M4 6.4l1.8 1.8M20 6.4l-1.8 1.8"];
  const DAY_SHAPES = {
    day: [[4.6, true], ["M12 1.8v2.6M12 19.6v2.6M1.8 12h2.6M19.6 12h2.6M4.8 4.8l1.8 1.8M17.4 17.4l1.8 1.8M4.8 19.2l1.8-1.8M17.4 6.6l1.8-1.8"]],
    dusk: [DAY_HALF, ["M2 14.5h20M8.6 18.4 12 21.8l3.4-3.4"], DAY_RAYS],
    dawn: [DAY_HALF, ["M2 14.5h20M8.6 21.6 12 18.2l3.4 3.4"], DAY_RAYS],
    dark: [["M19.5 14.5A8 8 0 0 1 9.5 4.5a8 8 0 1 0 10 10Z"]],
    twilight: [DAY_HALF, ["M2 14.5h20M6 18.8h12"], DAY_RAYS],
    q: [[8]],
  };
  const daySvg = (tag) => document.createElementNS("http://www.w3.org/2000/svg", tag);
  function dayShape([what, filled]) {
    const n = daySvg(typeof what === "number" ? "circle" : "path");
    if (typeof what === "number") { n.setAttribute("cx", "12"); n.setAttribute("cy", "12"); n.setAttribute("r", String(what)); }
    else n.setAttribute("d", what);
    if (filled) n.setAttribute("class", "dm__f");
    return n;
  }
  function dayMark() {
    const n = daySvg("svg");
    n.setAttribute("viewBox", "0 0 24 24");
    n.setAttribute("aria-hidden", "true");
    let was = null;
    return { node: n, put: (state) => {
      const s = state || "q";
      if (s === was) return;
      was = s;
      n.setAttribute("class", "dm dm--" + s);
      n.replaceChildren(...DAY_SHAPES[s].map(dayShape));
    } };
  }
  function dayShare(n, a, z) {         // a place on the bar, 0 (now) to 1 (a turn from now); no inline style but these two
    n.style.setProperty("--a", a.toFixed(4));
    if (z !== undefined) n.style.setProperty("--z", z.toFixed(4));
    return n;
  }
  function dayHours(now, turn, step) { // the clock's half hours within a turn from now, or its whole steps of `step` ms
    const out = [], off = new Date(now).getTimezoneOffset() * DAY_MIN;
    for (let t = Math.ceil((now - off + 1) / step) * step + off; t < now + turn; t += step) out.push(t);
    return out;
  }
  function dayBar() {                  // one turn of the planet from now: day full, dusk and dawn a slope (flat: dayGap), dark the line at the foot
    const n = h("div", "day__bar");
    n.setAttribute("aria-hidden", "true");
    let was = null;
    return { node: n, put: (l, now, turn, step = DAY_HALF_HOUR, want = null) => {      // want: a local hour to be framed (dsWhen)
      const key = [Math.floor(now / DAY_MIN), turn, step, want && want.at, l.state].concat(...l.changes).join();
      if (key === was) return;
      was = key;
      n.classList.toggle("day__bar--q", !l.state);
      if (!l.state) { n.replaceChildren(); return; }
      const kids = dayHours(now, turn, step).map((t) => dayShare(h("s", "day__tick"), (t - now) / turn));
      const flat = dayGap(l) ? " is-flat" : "";
      let from = now, s = l.state;
      for (const [k, ms] of l.changes.concat([[null, now + turn]])) {
        const to = Math.min(ms, now + turn);
        if (s !== "dark" && to > from) kids.push(dayShare(h("i", "is-" + s + flat), (from - now) / turn, (to - now) / turn));
        from = to;
        s = DAY_AFTER.get(k);
      }
      if (want) {                      // each time the hour stands whole on the bar, and what is left of one that runs; later than its end: an arrow there
        const hour = want.turn / 24, frames = [];
        for (let t = want.at; t + hour <= now + turn; t += want.turn) if (t + hour > now) frames.push(dayShare(h("b", "day__want"), Math.max(0, t - now) / turn, (t + hour - now) / turn));
        kids.push(...(frames.length || want.is ? frames : [h("b", "day__want is-past")]));
      }
      n.replaceChildren(...kids);
    } };
  }
  function dayAxis() {                 // the half hours in figures; none under "now" (`least`: its share of the bar), none past the pane
    const n = h("div", "day__axis");
    n.setAttribute("aria-hidden", "true");
    let was = null;
    return { node: n, put: (now, turn, step = DAY_HALF_HOUR, least = 0.12) => {
      const key = [Math.floor(now / DAY_MIN), turn, step, least].join();
      if (key === was) return;
      was = key;
      n.replaceChildren(dayShare(h("span", "is-now", "now"), 0), ...dayHours(now, turn, step).map((t) => [t, (t - now) / turn])
        .filter(([, x]) => x > least && x < 0.96).map(([t, x]) => dayShare(h("span", "", dsAlone ? dsAlone.hour(t) : timeText(t).replace(/ [AP]M$/, "")), x)));
    } };
  }
  // [alone: end]
  /* The line under a name: the job's title first (it tells two sites apart), then the town. */
  function dayUnder(p, lead) {
    const why = p.job || (lead ? null : DAY_WHY.get(p.why)), n = h("p", "day__s", why, p.sub ? h("i", "", (why ? " · " : "") + p.sub) : null);
    n.title = [why, p.sub].filter(Boolean).join(" · ");
    return n;
  }
  const dayName = (p) => { const n = h("p", "day__n", p.name); n.title = p.name; return n; };
  function dayLead(p) {                // the panel's one large reading: where the user is going, stands, or the job is
    const mark = dayMark(), bar = dayBar(), axis = dayAxis(), word = h("span", "day__w"), pre = h("span", ""), fig = h("b", ""), post = h("span", "");
    const then = [h("span", ""), h("b", ""), h("span", "")], line = h("p", "day__then", then);
    return {
      node: h("div", "day__lead", h("div", "day__at", h("p", "cap", DAY_WHY.get(p.why)), dayName(p), dayUnder(p, true), line),
              h("div", "", h("div", "day__now", mark.node, word, h("p", "day__fig", pre, fig, post)), bar.node, axis.node)),
      put: (x, now, turn, unsure) => {
        const l = dayLight(x, now, turn), w = dayWords(l, now, unsure), [a, z] = l.changes;
        mark.put(dayLook(l));
        for (const [n, s] of [[word, w.word], [pre, w.pre], [fig, w.fig], [post, w.post]]) { setText(n, s); show(n, !!s); }
        const words = l.state ? [a[0] + (unsure ? " about " : " "), timeText(a[1]), z ? " · " + z[0] + " " + timeText(z[1]) : ""] : [DAY_UNKNOWN, "", ""];
        words.forEach((s, i) => setText(then[i], s));
        dayTip(line, words.join(""));
        line.classList.toggle("day__q", !l.state);
        bar.put(l, now, turn);
        axis.put(now, turn);
      },
    };
  }
  /* Another place, or a hall. `p`: what stands still of a place; a hall's name and town are written live. */
  function dayRow(p, hall) {
    const mark = dayMark(), bar = dayBar(), name = p ? dayName(p) : h("p", "day__n"), sub = p ? dayUnder(p, false) : h("p", "day__s");
    const st = h("span", "day__st"), b = h("b", ""), word = h("span", "day__word", st, b), clk = h("span", "day__clock");
    return {
      node: h("div", "day__row" + (hall ? " day__row--hall" : ""), h("div", "day__at", mark.node, name, sub),
              h("div", "", h("div", "day__v", word, clk), bar.node)),
      put: (x, now, turn, unsure) => {
        const l = dayLight(x, now, turn), w = dayWords(l, now, unsure);
        if (!p) { setTip(name, x.name); setTip(sub, x.sub); }
        mark.put(dayLook(l));
        setText(st, w.word + (l.state ? ", " : " "));
        setText(b, w.phrase);
        b.classList.toggle("day__q", !l.state);
        dayTip(word, w.text);
        setText(clk, l.state ? l.changes[0][0] + " " + timeText(l.changes[0][1]) : "");
        bar.put(l, now, turn);
      },
    };
  }
  /* "25 guild halls, 14 in light, the longest first": in light is every one not dark, so dusk and dawn count. */
  function dayHallsHead() {
    const k = h("span", ""), c = h("span", "day__cnt"), axis = dayAxis();
    return { node: h("div", "day__hh", h("h3", "cap", k, c), axis.node), put: (now) => {
      const n = dayNow.halls.length, lit = dayNow.halls.filter((x) => dayLit(x, now) === true).length;
      setText(k, n + (n === 1 ? " guild hall" : " guild halls"));
      setText(c, lit ? lit + " in light, the longest first" : "none in light, the next one first");
      axis.put(now, dayNow.turn);
    } };
  }
  function dayLit(x, now) { const s = dayLight(x, now, dayNow.turn).state; return s ? s !== "dark" : null; }   // null: not known
  /* The panel's halls, in the service's order: the first two in light and the first dark one, so that a hall to wait for
     shows too; fewer of one kind, more of the other, and one of no known place last. */
  function dayPick(now, n) {
    const lit = [], dark = [], rest = [];
    for (const x of dayNow.halls) { const on = dayLit(x, now); (on ? lit : on === false ? dark : rest).push(x); }
    const a = Math.min(lit.length, Math.max(n - 1, n - dark.length)), z = Math.min(dark.length, n - a);
    return lit.slice(0, a).concat(dark.slice(0, z), rest).slice(0, n);
  }
  function dayHead(d, ...kids) {       // the name, "All halls", the trust at the right, the buttons
    const p = h("p", "day__trust", h("span", "", d.trust.say));
    if (d.trust.text) p.title = d.trust.text;
    return h("div", "day__h", h("h2", "cap", "Daylight" + (d.body ? " on " + d.body : "")), d.all ? dayButton("day__all pbtn--quiet", null, "All halls", dayAll) : null, p, kids);
  }
  // [alone: kit]
  function dayButton(cls, ic, words, on) {
    const b = h("button", "pbtn pbtn--sm" + (cls ? " " + cls : ""), ic ? icon(ic) : null, words);
    b.type = "button";
    b.addEventListener("click", on);
    return b;
  }
  // [alone: end]
  /* What the user sees where they stand, told to the service: it moves the clock, and the next message draws "Noted". */
  function dayAsk(d) {
    if (!d.ask.length) return null;
    const at = Date.now();
    return h("div", "day__ask", d.away ? h("span", "day__here", "Here:") : null, d.ask.map(([k, ms]) => {
      if (ms !== null) return h("span", "day__noted", icon("check"), "Noted, " + timeText(ms));
      const b = dayButton("", null, DAY_ASK.get(k), (e) => { if (!notTaken(e, at)) change("/api/daylight", { saw: k }, b, "The daylight clock", null, e); });
      return b;
    }));
  }
  function dayPanel(d, live) {
    const cols = h("div", "day__cols" + (d.sites.length && d.halls ? " day__cols--two" : ""));
    if (d.sites.length) {
      const rows = d.sites.map((p, i) => (i ? dayRow(p, false) : dayLead(p))), box = h("div", "day__sites", rows.map((r) => r.node));
      box.dataset.moreScope = "";
      rows.slice(1).forEach((r) => fresh(countRow(r.node, DAY_CUT.place), DAY_CUT.place));
      if (rows.length > 1) box.appendChild(moreLine("p", "day__more", "below", 0));
      cols.appendChild(box);
      live.push((now) => { if (dayNow && dayShown) rows.forEach((r, i) => { if (dayShown[i]) r.put(dayShown[i], now, dayNow.turn, dayNow.unsure); }); });
    }
    if (d.halls) {
      const head = dayHallsHead(), rows = Array.from({ length: d.halls }, () => dayRow(null, true));
      for (const r of rows) fresh(countRow(r.node, DAY_CUT.hall), DAY_CUT.hall);
      cols.appendChild(h("div", "day__halls", head.node, rows.map((r) => r.node)));
      live.push((now) => {
        if (!dayNow) return;
        head.put(now);
        dayPick(now, d.halls).forEach((x, i) => rows[i].put(x, now, dayNow.turn, dayNow.unsure));
      });
    }
    return cut(h("section", "", dayHead(d, dayAsk(d)), cols), DAY_CUT.panel);
  }

  /* The view's own blocks with the panel among them. Travel and Now: the block's rows as they come, then three halls; so too a
     job's view that shows no contract (the user, Dec 23: the halls went when Combat came up by itself on arrival). With one:
     the site of the job it shows (the row whose `contracts` holds its id) with that job's title, then the other jobs'
     sites, no halls, and nothing without a row; while a jump is under way, or no row holds the id, the rows as they come. */
  function dayPut(name, m, list) {
    if (!dayNow || !dayNow.panel || !DAY_VIEWS.has(name) || !Array.isArray(list)) return list;
    const after = DAY_VIEWS.get(name), c = !after && roObj(m.contract) && pkStr(m.contract.id) ? m.contract : null;
    let rows = dayNow.rows;
    const own = c && rows.length && rows[0].why !== "heading" ? rows.find((r) => r.ids.includes(c.id)) : null;
    if (own) rows = [Object.assign({}, own, { job: pkStr(c.title) || own.job })].concat(rows.filter((r) => r.why === "job" && r !== own));
    const halls = after || !roObj(m.contract) ? Math.min(DAY_HALLS, dayNow.halls.length) : 0;
    if (!rows.length && !halls) return list;
    dayShown = rows;
    const d = { body: dayNow.body, trust: dayNow.trust, ask: dayNow.ask, away: !rows.length || rows[0].why !== "here", all: dayNow.halls.length > halls,
                sites: rows.map((r) => ({ name: r.name, sub: r.sub, why: r.why, job: r.job })), halls: halls };
    const out = list.filter(Boolean), last = after ? out.reduce((x, b, i) => (after.includes(b.key) ? i : x), -1) : -1, foot = out.findIndex((b) => b.key === "ctl" || b.key === "hands");
    out.splice(last >= 0 ? last + 1 : foot >= 0 ? foot : out.length, 0, B("day", "day frame" + (dayNow.unsure ? " day--unsure" : ""), d, dayPanel));
    return out;
  }

  /* The strip's word, over the place's name: only for the place the cell names, so where the user is heading or stands. */
  const dayUi = { box: $("s-day"), mark: dayMark(), text: h("span", "dw__t") };
  function dayWord(now) {
    const n = dayUi.box, p = dayNow ? dayNow.rows[0] : null;
    if (!p || p.why === "job") {
      if (n.firstChild) { n.replaceChildren(); n.className = "dw"; n.removeAttribute("title"); }
      show(n, false);
      return;
    }
    const l = dayLight(p, now, dayNow.turn), w = dayWords(l, now, dayNow.unsure).text;
    if (!n.firstChild) n.append(dayUi.mark.node, dayUi.text);
    setClass(n, "dw dw--" + (l.state || "q"));
    dayUi.mark.put(dayLook(l));
    setText(dayUi.text, w);
    dayTip(n, p.name + ": " + w);
    show(n, true);
  }

  // ---------------------------------------------------------------- the Daylight section (plan T1144, stage C)
  /* The view "daylight": pick one of the planets and moons and see, for each place on it, light or dark, for how long, the time
     of the change, the local time and the ground. Its layout, one list, is the user's choice (Dec 24, 2026; DECISIONS PG-44).
     - **Data.** The places are GET /api/catalog/daylight, fetched when the view is first drawn and kept (`ds`, catFetch). What
       moves comes with the view's model (vDaylight): the body to open on, every body's clock, the user's own rows.
     - **One block whose data never changes**, so drawBlocks() keeps its node. A message and a second both reach it through its
       one live writer, dsTick(), which builds a part again only when what stands still in it differs. What is picked, typed and
       opened is page state: no request, nothing saved, and no message changes it.
     - **A place's light** is dsLight(), from the four times of its body's day; the mark, the bar, the hours and the words are
       the panel's own functions, so a place reads the same here and there.
     - **The order** is worked out at a new minute, at a moved clock and at each choice; not at a minute or a clock while the
       pointer or the keyboard is at work in the list (dsHeld): nothing slides away under a click. Texts go on. A mouse that
       was left lying there, or a line the keyboard once stood on, holds it for DS_HAND and no longer.
     - What gives way in a short region is the style sheet's (`.ds`); only the list scrolls.
     - **On a page of its own** (tools/pages.py) the same code runs with another `dsAlone`: what that page does its own way asks it. */
  const dsAlone = null;                // a page of its own does this its own way (web/alone/daylight.js)
  // [alone: daylight]
  const DS_HOME = "nyx-i", DS_HALLS = "Guild halls", DS_REGIONS = "Regions", DS_NO_TREES = "no trees", DS_FAILED = "The places could not be read";
  const DS_LOST = "Its place is not known";       // shorter than the panel's (DAY_UNKNOWN): whole beside a job's title
  const DS_MOST = 30;                  // rows of a group (in light, dark, an opened region's) at first, and how many more a press brings
  const DS_FOUND_MS = 180 * DAY_MIN;   // the bars of search results: several bodies, so three hours for all and not a turn
  const DS_WIDE = 1500;                // from this width what is picked stands left of the list (as the style sheet's query)
  const DS_LABEL = 72;                 // the least room of an hour's label, px
  const DS_SAY = new Map([["day", "Always light"], ["dusk", "Always twilight"], ["dark", "Always dark"]]);
  const DS_CHIPS = [[DS_REGIONS, (e) => e.k === "region"], [DS_HALLS, (e) => e.k === "hall"], ["Hostile sites", (e) => e.h], ["All", (e) => e.k !== "region"]];
  // the bodies that begin a family in the picker, each before its moons. Ignis is a moon: its planet, Pyro V, has no place on its ground
  const DS_STARTS = new Set(["nyx-i", "hurston", "crusader", "arccorp", "microtech", "pyro-i", "monox", "bloom", "pyro-iv", "ignis", "terminus"]), DS_ORPHAN = "ignis";
  const DS_LINE = 2;                   // of Stanton's families, on one line; the other systems wrap by themselves
  const DS_SHORT = new Map([["heading", "heading to"], ["here", "here"], ["job", "job"]]);
  const DS_HOURS = new Map([[0, "Midnight"], [6, "Dawn"], [12, "Noon"], [18, "Dusk"]]);      // of the 24 to pick from, the ones with a name
  const DS_FLAT = 5;                   // minutes: nearer than this "about now" stands alone; a clock that is 30 off says the count too
  /* The ground: a word always, and its drawing. Trees are filled, open ground is drawn in lines: whether trees stand in the way
     of a shot is what the user picks a place by. In this order stand the filter's chips. */
  const DS_GROUND = new Map([["Desert", "M1.5 17c4.2-6.5 7.6-6.5 11 0M9.6 12.6c3-4.4 6-4 12.9 4.4M3 21h18"], ["Barren", "M2 17.5h20M7.5 13h1M14.5 14h1"], ["Rock", "M3 19.5 5 11l6-5 6.5 3L21 19.5ZM11 6l1.5 6.5"],
    ["Grass", "M12 21V6M7.5 21c0-5.5-1.2-8-4.5-10.5M16.5 21c0-5.5 1.2-8 4.5-10.5M2 21h20"], ["Savanna", "M3.5 9.5c1.5-5 15.5-5 17 0ZM12 9.5V21M7 21h10"], ["Forest", "M12 2.5 6.8 10h2.6l-4.2 7h13.6l-4.2-7h2.6ZM12 17v5"],
    ["Snow", "M12 2v20M3.3 7l17.4 10M20.7 7 3.3 17"], ["Tundra", "M2 19h20M6 19v-4M9 19l-1.5-3M15 19v-4M18 19l1.5-3"], ["Mountains", "M1.5 19.5 9 6l4.2 7.2 2.6-3.9 6.7 10.2Z"], ["Alpine", "M2 20 12 3.5 22 20ZM8.1 10l2.1 2 1.8-2.2 1.8 2.2 2.1-2"],
    ["Arctic", "M12 2v20M3.3 7l17.4 10M20.7 7 3.3 17"], ["Beach", "M2 9c2.5-3 4.5-3 6.7 0s4.3 3 6.6 0 4.2-3 6.7 0M2 17c2.5-3 4.5-3 6.7 0s4.3 3 6.6 0 4.2-3 6.7 0"], ["Swamp", "M7 15V6M12 15V2.5M17 15V8M2 20c2.5-2.6 4.5-2.6 6.7 0s4.3 2.6 6.6 0 4.2-2.6 6.7 0"],
    ["Volcanic", "M2 20 9 9h6l7 11ZM10 5.5V3M14 5.5V3"], ["Acid", "M12 3c4 5 6 7.5 6 11a6 6 0 0 1-12 0c0-3.5 2-6 6-11Z"], ["City", "M3 21V11h6v10M9 21V4h7v17M16 21v-8h5v8M2 21h20"], ["Scrapyard", "M2 17.5h20M7.5 13h1M14.5 14h1"]]);
  const DS_WOODS = new Set(["Forest", "Savanna"]);
  const DS_TREES = ["", "scattered trees", "trees can grow"];     // `t`: models that stand there; a climate where trees live. Two claims, never one for the other
  const DS_NO_CLOCK = Object.freeze({ shift: 0, state: null, text: "", unsure: true, err: 30 });
  const ds = { cat: null, cstate: "none", cerr: "", cseq: 0,       // the places (catFetch)
    m: null,                           // the newest model, clean
    want: false,                       // "All halls" was pressed: the view's next opening is Nyx I with the guild halls
    body: null, picked: null,          // the body shown; the one the user picked last on this page
    chip: DS_REGIONS, ground: null, q: "", open: null, more: null, ui: null,
    hour: null, hours: false };        // the local time wanted, 0 (midnight) to 23, or null for any; whether the 24 stand open

  // ---- what comes in
  function dsModel(a) {                // the catalog, clean, or null
    if (!roObj(a) || !Array.isArray(a.bodies)) return null;
    const by = new Map();
    for (const b of a.bodies) {
      if (!roObj(b) || !pkStr(b.key) || !pkStr(b.name) || by.has(b.key) || !num(b.turn_ms) || b.turn_ms < DAY_TURN[0] * DAY_MIN || b.turn_ms > DAY_TURN[1] * DAY_MIN) continue;
      const places = (Array.isArray(b.places) ? b.places : []).filter((e) => roObj(e) && pkStr(e.n)).map((e) => ({
        p: pkStr(e.p), n: e.n, k: pkStr(e.k), h: e.h === 1, s: pkStr(e.s), g: pkStr(e.g), r: pkStr(e.r), t: e.t === 1 || e.t === 2 ? e.t : 0, m: e.m === 1,
        a: DS_SAY.has(e.a) ? e.a : null, c: [0, 1, 2, 3].map((i) => (Array.isArray(e.c) && num(e.c[i]) ? e.c[i] : null)), z: num(e.z) ? e.z : null }));
      const count = new Map();
      for (const e of places) if (e.r) count.set(e.r, (count.get(e.r) || 0) + 1);
      by.set(b.key, { key: b.key, name: b.name, system: pkStr(b.system) || "", turn: b.turn_ms, g: pkStr(b.g), bare: !pkStr(b.g) && !places.some((e) => e.g), places: places, by: new Map(places.map((e) => [e.p, e])), count: count });
    }
    return by.size ? { by: by, still: (Array.isArray(a.still) ? a.still : []).filter((x) => roObj(x) && pkStr(x.name) && pkStr(x.say)).slice(0, 8) } : null;
  }
  const dsClock = (key) => ds.m.clocks.get(key) || DS_NO_CLOCK;
  const dsBody = () => ds.cat.by.get(ds.body) || ds.cat.by.get(DS_HOME) || ds.cat.by.values().next().value;
  function dsFetch() {
    catFetch(ds, "/api/catalog/daylight", dsModel, "the answer was not the places", () => { if (ds.ui && ds.ui.root.isConnected) dsTick(nowMs()); });
  }

  // ---- a place's light
  const dsPast = (at, turn, shift, now) => (((now - at - shift) % turn) + turn) % turn;      // the ms since it was last there
  /* `e.c`: the ms of its body's day at which light, sunrise, sunset and dark come, null where one never does (the service's
     own arithmetic, daylight.light: equal to the ms). `e.a`: one light for good. A place with a gap goes by the changes it
     has: with no full dark, dusk to the middle of the night, then dawn; with no full day, dawn to noon, then dusk (dayGap: one word for both). */
  function dsLight(e, turn, shift, now) {
    if (e.a) return { state: e.a, changes: [], always: true };
    const past = (t) => dsPast(t, turn, shift, now), c = e.c, half = (a, b) => past(c[a]) < dsPast(c[a], turn, 0, c[b]) / 2, ch = [];
    ["light", "sunrise", "sunset", "dark"].forEach((k, i) => { if (c[i] !== null) ch.push([k, Math.round(now + turn - past(c[i]))]); });
    if (!ch.length) return { state: null, changes: [] };
    ch.sort((a, b) => a[1] - b[1]);
    let s = DAY_BEFORE.get(ch[0][0]);
    if (c[3] === null && s === "dawn" && half(2, 1)) s = "dusk";
    else if (c[2] === null && s === "dusk" && half(0, 3)) s = "dawn";
    return { state: s, changes: ch };
  }
  function dsLocal(noon, turn, shift, now) {     // "14:20" by the place's own sun, down to ten minutes (daylight.local_time)
    const n = Math.floor(((12 + (24 * dsPast(noon, turn, shift, now)) / turn) % 24) * 6 + 1e-6) % 144;
    return two(Math.floor(n / 6)) + ":" + two((n % 6) * 10);
  }
  function dsSpread(l, now, turn, span) {        // a bar longer than a turn: each change again a turn later, to the bar's end
    if (span <= turn || !l.changes.length) return l;
    const ch = [];
    for (const [k, ms] of l.changes) for (let t = ms; t < now + span; t += turn) ch.push([k, t]);
    return { state: l.state, changes: ch.sort((a, b) => a[1] - b[1]) };
  }
  // ---- a local time wanted (ds.hour): each line says how long until it is that hour there
  const dsHour = (hour) => two(hour) + ":00";
  /* When a place's own clock reads the hour, to the ms (daylight.at_local's sum and rule; STATE.md, "When it is a wanted hour
     there"): `at` is the next time, or, where the nearest one, to come or just over, is no farther off than the clock may be
     (`err`), that one; `is`: it is about now. */
  function dsWhen(noon, turn, shift, err, hour, now) {
    const next = Math.round(now + ((((noon + shift + ((hour - 12) / 24) * turn - now) % turn) + turn) % turn)), last = next - turn;
    return now - last <= Math.min(err, next - now) ? { at: last, is: true, err: err, turn: turn } : { at: next, is: next - now <= err, err: err, turn: turn };
  }
  const dsWish = (noon, turn, shift, err, now) => (ds.hour === null || noon === null || !turn ? null : dsWhen(noon, turn, shift, err * DAY_MIN, ds.hour, now));
  function dsRange(a, b) {             // "9:12 to 9:22 AM", "11:50 AM to 12:20 PM", "21:12 to 21:22"
    const x = timeText(a), y = timeText(b), half = /\s[ap]m$/i;
    return (half.test(x) && x.slice(-2) === y.slice(-2) ? x.replace(half, "") : x) + " to " + y;
  }
  /* The words of it: "22:00 in 16 min" and "at 9:36 AM"; "22:00 about now" and, as wide as the clock may be off, "9:13 to
     9:23 AM". The minute is the full one after the moment, so that at that minute it is that hour there. */
  function dsSoon(w, now, unsure) {
    const n = Math.floor(Math.abs(w.at - now) / DAY_MIN), flat = w.is && n < DS_FLAT, past = !flat && w.at < now, at = Math.ceil(w.at / DAY_MIN) * DAY_MIN;
    return { pre: dsHour(ds.hour) + " " + (flat || past ? "" : "in ") + (flat ? "" : n < 1 ? "under " : unsure ? "about " : ""), fig: flat ? "about now" : Math.max(1, n) + " min", post: past ? " ago" : "",
             clock: w.is ? dsRange(at - w.err, at + w.err) : "at " + timeText(at) };
  }
  /* The light at that hour where the hour promises another (a sun that never sets, a place near a pole): [the mark's shape, its
     words], else null. Dark is promised from 20:00 to 03:59, light from 07:00 to 16:59; between them nothing is, the bar shows it. */
  function dsOdd(l) {
    const look = l.state === "day" || l.state === "dark" ? l.state : "twilight", want = ds.hour >= 20 || ds.hour < 4 ? "dark" : ds.hour >= 7 && ds.hour < 17 ? "day" : null;
    if (!l.state || !want || look === want) return null;
    return [look, l.always ? DS_SAY.get(l.state).toLowerCase() : (look === "day" ? "light" : look) + " then"];
  }
  /* In light first (dusk and dawn count): always light, then the ones that never get fully dark, then the most light left at the
     top, twilight for good last of them; then the dark ones, the first to get light at the top; the ones not known last. Where no
     place has a gap that is the panel's order (daylight._order), so the same 25 halls stand in the same order. */
  function dsRank(l) {
    const at = (k) => { const c = l.changes.find((x) => x[0] === k); return c ? c[1] : Infinity; };
    if (!l.state) return [2, 0];
    if (l.state === "dark") return [1, at("light")];
    return [0, l.always ? (l.state === "day" ? -Infinity : Infinity) : at("dark") === Infinity ? -Number.MAX_VALUE : -at("dark")];
  }
  function dsNear(w, now) {            // with an hour wanted: about now, the nearest first; then the soonest; last the ones with no local time
    return !w ? [2, 0] : w.is ? [0, Math.abs(w.at - now)] : [1, w.at];
  }
  function dsSort(xs, now) {           // in order, each with its group's number in `rank`
    const less = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
    return xs.map((x) => [ds.hour === null ? dsRank(x.light(now)) : dsNear(x.when(now), now), x]).sort(([a, x], [b, y]) => less(a[0], b[0]) || less(a[1], b[1]) || less(x.name, y.name)).map(([r, x]) => Object.assign(x, { rank: r[0] }));
  }

  // ---- a line. An item `x`: what stands still of it, and at a moment its light, its local time, when it is the hour wanted, its trust
  function dsItem(b, e, more) {
    return Object.assign({ id: b.key + "/" + e.p, name: e.n, region: e.k === "region", places: b.count.get(e.n) || 0, g: b.g || b.bare ? null : e.g || "?", t: e.t, m: e.m, town: e.s, turn: b.turn,
      light: (now) => dsLight(e, b.turn, dsClock(b.key).shift, now), local: (now) => (e.z === null ? null : dsLocal(e.z, b.turn, dsClock(b.key).shift, now)),
      when: (now) => dsWish(e.z, b.turn, dsClock(b.key).shift, dsClock(b.key).err, now), unsure: () => dsClock(b.key).unsure }, more);
  }
  /* A row of the user's own: its times are the model's; its ground, trees and town the catalog's when the place is in it. */
  function dsOwnItem(r, i) {
    const b = ds.cat ? ds.cat.by.get(r.body) : null, e = b && r.place ? b.by.get(r.place) : null, turn = b ? b.turn : dayNow && dayNow.key === r.body ? dayNow.turn : null, cut = r.ground ? " · " + r.ground : null;
    const sub = r.sub && cut && r.sub.endsWith(cut) ? r.sub.slice(0, -cut.length) : r.sub === r.ground ? null : r.sub;
    return { id: "own/" + i, name: r.name, why: r.why, job: r.job, own: true, g: b && (b.g || b.bare) ? null : (e ? e.g : r.ground) || (r.state && b ? "?" : null), t: e ? e.t : 0, m: !!e && e.m, town: e ? e.s : sub, turn: turn || DS_FOUND_MS,
      light: (now) => (r.state || !e || !e.a ? dayLight(r, now, turn || DAY_TURN[1] * DAY_MIN) : dsLight(e, b.turn, 0, now)), local: (now) => (r.noon !== null && turn ? dsLocal(r.noon, turn, 0, now) : null),
      when: (now) => dsWish(r.noon, turn, 0, dsClock(r.body).err, now), unsure: () => dsClock(r.body).unsure };
  }
  function dsGround(word) {
    const n = h("span", "ds__g" + (word === "?" ? " is-q" : "")), d = DS_GROUND.get(word);
    if (d) {
      const v = daySvg("svg");
      v.setAttribute("viewBox", "0 0 24 24");
      v.setAttribute("class", "ds__gi" + (DS_WOODS.has(word) ? " ds__gi--trees" : ""));
      v.setAttribute("aria-hidden", "true");
      v.appendChild(dayShape([d, false]));
      n.appendChild(v);
    }
    n.appendChild(h("span", "", word === "?" ? "Ground ?" : word));
    return n;
  }
  /* What stands still of a line, as text: a line is built again when this differs. */
  const dsStill = (x) => JSON.stringify([x.id, x.name, x.region, x.places, x.g, x.t, x.m, x.town, x.why, x.job, x.of, ds.open === x.id]);
  function dsRow(x) {
    const mark = dayMark(), bar = dayBar(), st = h("span", "day__st"), fig = h("b", ""), post = h("span", "day__st"), then = dayMark(), odd = h("span", "day__odd", then.node), word = h("span", "day__word", st, fig, post, odd), clk = h("span", "day__clock"), loc = h("b", ""), local = h("span", "ds__loc", "local ", loc);
    const name = h("p", "day__n", dsAlone ? dsAlone.words(x.name) : x.name), copy = dsAlone && !x.region ? dsAlone.copy(name, x.id) : null, trees = [DS_TREES[x.t], x.m ? "mixed ground" : ""].filter(Boolean).join(" · "), tail = [x.job, x.town].filter(Boolean).join(" · "), quiet = [x.of, trees, tail].filter(Boolean);
    name.title = x.name;
    let last = null;                   // the quiet line; a region's says how many places it has, and opens to them
    if (x.region && !x.own && !x.of) {
      last = h("button", "ds__open", trees ? h("span", "ds__tr", trees + " · ") : null, x.places + (x.places === 1 ? " place" : " places"), icon("down", ds.open === x.id ? "is-up" : ""));
      last.type = "button";
      last.dataset.k = "open/" + x.id;
      last.setAttribute("aria-expanded", String(ds.open === x.id));
      last.setAttribute("aria-label", x.name + ", " + x.places + " places");
    } else if (quiet.length) {
      last = h("span", "ds__town", x.of && quiet.length > 1 ? x.of + " · " : x.of, trees ? h("span", "ds__tr", trees) : null, trees && tail ? " · " : null, tail);
      last.title = quiet.join(" · ");
    }
    const lost = [x.job, DS_LOST].filter(Boolean).join(" · "), off = h("span", "ds__town", lost), under = h("div", "ds__u" + (x.g ? "" : " ds__u--nog"), x.g ? dsGround(x.g) : null, local, last);
    const node = h("div", "ds__row" + (x.region || x.own ? " ds__row--big" : "") + (x.region && !x.own && !x.of ? " ds__row--region" : "") + (ds.open === x.id ? " is-open" : ""),
      h("div", "day__at", mark.node, h("div", "ds__nl", x.why ? h("span", "ds__tag", x.why === "job" ? "Job" : DAY_WHY.get(x.why)) : null, name), copy, under, off), h("div", "ds__r", h("div", "day__v", word, clk), bar.node));
    node.dataset.id = x.id;
    off.title = lost;
    return { node: node, still: dsStill(x), put: (x, now, span, step) => {
      const l = x.light(now), unsure = x.unsure(), w = dayWords(l, now, unsure), at = x.local(now), known = !!l.state;
      const wish = known ? x.when(now) : null, t = wish && dsSoon(wish, now, unsure), sky = wish && dsOdd(x.light(Math.max(wish.at, now)));      // of an hour just over: the light now
      mark.put(dayLook(l));
      setText(st, t ? t.pre : l.always ? "" : w.word + (known ? ", " : " ") + (w.pre ? w.pre + " " : ""));
      setText(fig, t ? t.fig : l.always ? w.word : known ? w.fig + " " + w.post : "?");
      fig.classList.toggle("day__q", !known);
      setText(post, t ? t.post : "");
      show(odd, !!sky);
      if (sky) then.put(sky[0]);
      dayTip(word, t ? t.pre + t.fig + t.post + (sky ? ", " + sky[1] : "") : w.text);
      setText(clk, t ? t.clock : l.changes.length ? l.changes[0][0] + " " + timeText(l.changes[0][1]) : "");
      show(local, at !== null);
      setText(loc, at || "");
      show(under, known);
      show(off, !known);
      bar.put(dsSpread(l, now, x.turn, span || x.turn), now, span || x.turn, step, wish);
      node.classList.toggle("is-unsure", unsure);
    } };
  }

  // ---- the parts, each built again only when its key (what stands still in it) differs
  function dsKeyed(u, name, key, build) {
    const k = JSON.stringify(key);
    if (u.keys[name] === k) return false;
    u.keys[name] = k;
    const a = document.activeElement, had = a && a.dataset && a.dataset.k && u.root.contains(a) ? a.dataset.k : null;      // the keyboard's place, where the build took it away
    build();
    if (had && !u.root.contains(document.activeElement)) { const n = Array.from(u.root.querySelectorAll("[data-k]")).find((x) => x.dataset.k === had); if (n) n.focus({ preventScroll: true }); }
    return true;
  }
  /* A choice: what was opened, filtered and scrolled goes back to its start, but for what `keep` names. */
  function dsSet(what, keep) {
    Object.assign(ds, { open: null, more: null }, keep ? {} : { ground: null }, what);
    if (!dsAlone) ds.ui.scroll.scrollTop = 0;
    dsTick(nowMs());
    if (dsAlone) dsAlone.chose();
  }
  function dsPick(key) {
    ds.ui.find.value = "";
    ds.picked = key;
    dsSet({ body: key, q: "" }, key === ds.body);
  }
  function dsPicker(u, body) {
    dsKeyed(u, "picker", ds.cseq, () => {
      const lines = [], note = (x) => h("p", "dsp__note", x.name + ": " + x.say);
      u.bodies = new Map();
      for (const b of ds.cat.by.values()) {
        let line = lines[lines.length - 1];
        const start = DS_STARTS.has(b.key), first = !line || line.system !== b.system;
        if (first || (start && b.system === "Stanton" && line.fams.length === DS_LINE)) lines.push(line = { system: b.system, first: first, fams: [] });
        if (start || !line.fams.length) line.fams.push(h("div", "dsp__fam"));
        const why = h("i", ""), n = h("button", "dsp__b" + (start && b.key !== DS_ORPHAN ? " dsp__b--planet" : ""), b.name, why);
        n.type = "button";
        n.addEventListener("click", (e) => { if (e.detail < 2 && (ds.q || dsBody() !== b)) dsPick(b.key); });
        line.fams[line.fams.length - 1].appendChild(n);
        u.bodies.set(b.key, { node: n, why: why });
      }
      const of = (sys) => ds.cat.still.filter((x) => x.system === sys), beside = lines[0].system;       // the first system's note stands beside its bodies
      u.pick.replaceChildren(...(dsAlone ? [dsAlone.at] : []), ...lines.flatMap((l, i) => {
        const end = !lines[i + 1] || lines[i + 1].system !== l.system;
        return [h("div", "dsp__sys" + (i ? "" : " dsp__sys--first"), h("h2", "cap", l.first ? l.system : ""), h("div", "dsp__fams", l.fams, i ? null : of(beside).map(note)), i ? null : u.findBox)].concat(end && l.system !== beside ? of(l.system).map(note) : []);
      }));
    });
    const own = new Map();
    for (const r of ds.m.rows) if (!own.has(r.body)) own.set(r.body, r.why);
    for (const [k, b] of u.bodies) {
      const on = !ds.q && k === body.key;
      b.node.classList.toggle("is-on", on);
      b.node.setAttribute("aria-pressed", String(on));
      setText(b.why, own.has(k) ? " · " + DS_SHORT.get(own.get(k)) : "");
    }
    if (dsAlone) dsAlone.shown(body);
  }
  function dsHead(u, body) {
    const c = dsClock(body.key), d = dayNow && dayNow.key === body.key ? dayNow : null, ask = d ? d.ask : [], away = !!d && (!d.rows.length || d.rows[0].why !== "here"), whole = body.g || (body.bare ? "?" : null);
    const mins = Math.round(body.turn / DAY_MIN);
    dsKeyed(u, "head", [body.name, c.state, c.text, ask, away, whole, mins], () => u.head.replaceChildren(h("h1", "ds__body", body.name),
      h("div", "ds__t", h("p", "ds__trust" + (c.state === "checked" ? " ds__trust--checked" : ""), icon(c.state === "checked" ? "check" : "clock"), h("span", "", c.text || "No clock for it")), dayAsk({ ask: ask, away: away })),
      h("p", "ds__say", whole ? h("span", "ds__whole", dsGround(whole), whole === "?" ? null : " everywhere") : null, h("span", "ds__day", "A day here is " + Math.floor(mins / 60) + " h " + two(mins % 60) + " min. Local time goes by its sun, highest at noon."))));
  }
  function dsOwn(u, key, now) {
    const xs = ds.m.rows.filter((r) => r.body === key).map(dsOwnItem);
    dsKeyed(u, "own", xs.map(dsStill), () => {
      u.ownRows = xs.map(dsRow);
      const more = (n, cls) => (xs.length > n ? h("p", "ds__plus " + cls, "+" + (xs.length - n) + " more") : null);
      u.own.replaceChildren(...[u.ownRows.map((r) => r.node), more(1, "ds__plus--short"), more(4, "ds__plus--wide")].flat().filter(Boolean));
    });
    show(u.own, xs.length > 0);
    xs.forEach((x, i) => u.ownRows[i].put(x, now, null, dsStep(x.turn, u.room)));
  }
  function dsStep(span, room) {        // the hours over the bars and their lines: as close as their labels leave room for
    const least = dsAlone ? dsAlone.label() : DS_LABEL;
    return ([30, 60, 120, 180, 360].find((m) => ((m * DAY_MIN) / span) * room >= least) || 720) * DAY_MIN;
  }
  /* What the list holds: the places found, or the body's by chip and ground. */
  function dsHolds(body) {
    if (ds.q) {
      const q = ds.q.toLowerCase();
      return { xs: Array.from(ds.cat.by.values()).flatMap((b) => b.places.filter((e) => e.k !== "region" && (e.n + "\n" + (e.s || "")).toLowerCase().includes(q)).map((e) => dsItem(b, e, { of: b.name, g: e.g || b.g || "?" }))), grounds: [], woods: false };
    }
    const nyx = body.places.some((e) => e.k === "region"), chip = nyx ? DS_CHIPS.find((c) => c[0] === ds.chip) : DS_CHIPS[3], regions = nyx && ds.chip === DS_REGIONS;
    const es = body.places.filter(chip[1]), ground = (e) => e.g || body.g, all = new Set(es.map(ground).filter(Boolean)), open = (e) => !!ground(e) && !e.t && !DS_WOODS.has(ground(e));
    const grounds = regions || all.size < 2 ? [] : Array.from(DS_GROUND.keys()).filter((g) => all.has(g)).concat(Array.from(all).filter((g) => !DS_GROUND.has(g)));
    const woods = !regions && es.some((e) => e.t || DS_WOODS.has(ground(e))) && es.some(open);
    if (!regions && ds.ground && !(ds.ground === DS_NO_TREES ? woods : grounds.includes(ds.ground))) ds.ground = null;
    return { nyx: nyx, regions: regions, grounds: grounds, woods: woods, xs: es.filter((e) => regions || !ds.ground || (ds.ground === DS_NO_TREES ? open(e) : ground(e) === ds.ground)).map((e) => dsItem(body, e)) };
  }
  function dsSeg(name, cls, rows, on, pick) {
    return h("div", "seg" + cls, rows.map(([v, words, n]) => {
      const inp = h("input", "");
      inp.type = "radio";
      inp.name = "ds-" + name;
      inp.checked = v === on;
      inp.dataset.k = name + "/" + v;
      inp.addEventListener("change", () => { if (inp.checked) pick(v); });
      return h("label", "seg__b", inp, words, n === undefined ? null : h("small", "", String(n)));
    }));
  }
  /* "Local time any" and an arrow, among the filters: pressed, the day's 24 hours stand open under them, and one press picks
     one and closes them. With an hour set "Local time 22:00", and an x beside it that takes it off, as the hour pressed again does. */
  function dsHourPress(what) {         // the pressed button may be gone after it: the keyboard then stands on the control's own
    const u = ds.ui, had = u.bar.contains(document.activeElement);
    what();
    if (had && !u.root.contains(document.activeElement)) u.bar.querySelector(".dst__at").focus({ preventScroll: true });
  }
  const dsHourOpen = () => dsHourPress(() => { ds.hours = !ds.hours; dsTick(nowMs()); });
  const dsHourPick = (hour) => dsHourPress(() => dsSet({ hour: hour, hours: false, open: ds.open }, true));      // an opened region stays open: it is the place asked about
  function dsHourButton(cls, key, press, ...kids) {
    const b = h("button", cls, kids);
    b.type = "button";
    b.dataset.k = "hour/" + key;
    b.addEventListener("click", (e) => { if (e.detail < 2) press(); });
    return b;
  }
  function dsHours() {                 // [the control, the open hours or null]
    const at = dsHourButton("dst__at", "at", dsHourOpen, h("span", "", "Local", h("span", "dst__w", " time")), " ", h("b", "", ds.hour === null ? "any" : dsHour(ds.hour)), icon("down"));
    const off = ds.hour === null ? null : dsHourButton("dst__x", "off", () => dsHourPick(null), icon("x"));
    at.setAttribute("aria-expanded", String(ds.hours));
    if (off) off.setAttribute("aria-label", "Any local time");
    const all = !ds.hours ? null : h("div", "dst__hours", Array.from({ length: 24 }, (_, i) => {
      const name = DS_HOURS.get(i), b = dsHourButton("dst__h" + (name ? " dst__h--named" : ""), i, () => dsHourPick(i === ds.hour ? null : i), name ? h("span", "", name) : null, two(i));
      b.setAttribute("aria-label", (name ? name + ", " : "") + dsHour(i));
      b.setAttribute("aria-pressed", String(i === ds.hour));
      return b;
    }));
    return [h("div", "dst" + (ds.hour === null ? "" : " is-set") + (ds.hours ? " is-open" : ""), at, off), all];
  }
  function dsBar(u, body, has) {
    const some = (n, one, many) => n + " " + (n === 1 ? one : many), bodies = ds.q ? new Set(has.xs.map((x) => x.of)).size : 0;
    dsKeyed(u, "bar", [ds.hour, ds.hours].concat(ds.q ? [ds.q, has.xs.length, bodies] : [body.key, has.nyx && ds.chip, has.grounds, has.woods, ds.ground]), () => {
      const chips = has.nyx ? DS_CHIPS.map(([c, on]) => [c, c, body.places.filter(on).length]) : null, on = ds.ground;
      const ground = has.grounds.length || has.woods ? [["", "Any ground"]].concat(has.woods ? [[DS_NO_TREES, "No trees"]] : [], has.grounds.map((g) => [g, g])) : null;
      const [time, hours] = dsHours();
      u.bar.replaceChildren(...(ds.q ? [h("p", "ds__found", h("b", "", has.xs.length ? some(has.xs.length, "place", "places") : "No place"), " with “" + ds.q + "”" + (has.xs.length ? " on " + some(bodies, "body", "bodies") : "")),
                                        dayButton("pbtn--quiet", "x", "Clear", () => { u.find.value = ""; dsSet({ q: "" }); u.find.focus({ preventScroll: true }); }), time]
        : [chips && dsSeg("chip", "", chips, ds.chip, (v) => dsSet({ chip: v }, true)), time, ground && dsSeg("ground", " ds__gf", ground, on || "", (v) => dsSet({ ground: v || null }, true))]).concat(hours).filter(Boolean));
      const words = u.bar.querySelector(".ds__gf");      // on a phone they slide: the picked one is slid into sight
      if (words && words.scrollWidth > words.clientWidth) words.scrollLeft = words.querySelector(":checked").parentNode.offsetLeft - words.firstChild.offsetLeft;
    });
  }

  // ---- the list
  const DS_HAND = 20000;
  const dsHeld = (u) => (dsAlone ? dsAlone.held(u.scroll) : performance.now() - u.hand < DS_HAND && (u.scroll.matches(":hover") || !!u.scroll.querySelector(":focus-visible")));
  function dsHands(u) {                // u.hand: when a hand was last at work in the list. The browser sends a still pointer's place again when a line moves under it: that is none
    let at = null;
    for (const what of ["pointerdown", "wheel", "keydown", "focusin"]) u.scroll.addEventListener(what, () => { u.hand = performance.now(); }, { passive: true });
    u.scroll.addEventListener("pointermove", (e) => {
      const now = e.screenX + " " + e.screenY;
      if (now !== at) u.hand = performance.now();
      at = now;
    }, { passive: true });
  }
  const dsMore = (k) => (ds.more && ds.more[k]) || DS_MOST;
  function dsList(u, body, has, now) {
    const old = new Map(u.rows.map((r) => [r.still, r])), rows = [], one = has.regions ? "region" : "place";
    const line = (x) => { const s = dsStill(x), r = old.get(s) || dsRow(x); r.x = x; rows.push(r); return r.node; };
    const more = (k, n) => {
      if (n <= dsMore(k)) return [];
      const b = dayButton("pbtn--quiet ds__more", "down", "Show " + Math.min(DS_MOST, n - dsMore(k)) + " more", (e) => { if (e.detail > 1) return; ds.more = Object.assign({}, ds.more, { [k]: dsMore(k) + DS_MOST }); dsTick(nowMs()); });
      b.dataset.k = "more/" + k;
      return [b];
    };
    const group = (title, xs, k, tail) => {
      const cnt = xs.length ? xs.length + " " + one + (xs.length > 1 ? "s" + tail : "") : "none now";
      return [h("div", "ds__hh", h("h2", "cap", title, h("span", "day__cnt", cnt)))].concat(xs.slice(0, dsMore(k)).map((x) => {
        const n = line(x);
        if (!x.region || ds.open !== x.id) return n;
        const kids = dsSort(body.places.filter((e) => e.r === x.name).map((e) => dsItem(body, e, { g: null })), now);      // its own line has said the ground
        return h("div", "ds__grp", n, h("div", "ds__kids", kids.slice(0, dsMore("kids")).map(line), more("kids", kids.length), dsAlone ? dsAlone.close(x) : null));
      }), more(k, xs.length));
    };
    const xs = dsSort(has.xs, now), a = document.activeElement, had = u.scroll.contains(a) && a.dataset.k, some = (ranks) => xs.filter((x) => ranks.includes(x.rank));
    const hour = dsHour(ds.hour), soon = "About " + hour + " now";
    const groups = ds.hour === null ? [["In light", some([0]), "lit", ", the most light left first"], ["Dark", some([1, 2]), "dark", ", the first to get light first"]]
      : [[soon, some([0]), "now", ", the nearest first"], [hour + " later", some([1]), "later", ", the soonest first"], ["No local time", some([2]), "none", ""]].filter((g) => g[1].length);
    u.list.replaceChildren(...(xs.length ? [u.ax].concat(...groups.map((g) => group(...g)))
                                          : [h("p", "ds__none", ds.q ? "No place or town has that in its name." : "No place to show.")]));
    u.rows = rows;
    if (had) { const n = Array.from(u.list.querySelectorAll("[data-k]")).find((x) => x.dataset.k === had); if (n) n.focus({ preventScroll: true }); }
  }
  function dsOpenRegion(e) {
    const n = e.target.closest(".ds__row--region"), u = ds.ui;
    if (!n || e.detail > 1) return;
    ds.open = ds.open === n.dataset.id ? null : n.dataset.id;
    ds.more = null;
    dsTick(nowMs());
    const g = ds.open && u.list.querySelector(".ds__grp");
    if (dsAlone) dsAlone.turned(n.dataset.id);
    else if (g) u.scroll.scrollTop = g.offsetTop - u.ax.offsetHeight - u.list.querySelector(".ds__hh").offsetHeight;      // its line stands under the group's head
  }

  // ---- the whole
  function dsTick(now) {
    const u = ds.ui, cat = ds.cstate === "held" ? ds.cat : null, body = cat && dsBody(), wide = dsAlone ? dsAlone.wide() : u.root.clientWidth >= DS_WIDE, minute = Math.floor(now / DAY_MIN);
    dsKeyed(u, "frame", [ds.cstate, wide, !!ds.q], () => {         // where the parts stand
      const about = wide && !ds.q;
      if (cat) {
        u.main.replaceChildren(...(wide || ds.q ? [u.bar, u.scroll] : [u.head, u.own, u.bar, u.scroll]));
        if (about) u.about.replaceChildren(u.head, u.own);
        if (!u.side.isConnected) u.root.replaceChildren(u.side, u.main);
        show(u.about, about);
      } else {
        const failed = ds.cstate === "failed";
        u.main.replaceChildren(h("div", "otab__state", h("p", "vfail__t", failed ? DS_FAILED : "Reading the places"), failed ? [h("p", "vfail__sub", ds.cerr), dayButton("", null, "Try again", (e) => { if (e.detail < 2) dsFetch(); })] : null), u.own);
        u.root.replaceChildren(u.main);
      }
      u.root.classList.toggle("ds--bare", !cat);
    });
    if (!cat) { u.room = u.own.clientWidth / 2; dsOwn(u, ds.body, now); return; }
    u.room = u.axis.node.clientWidth || u.room;
    dsPicker(u, body);
    dsHead(u, body);
    if (!ds.q) dsOwn(u, body.key, now);
    const clock = Array.from(ds.m.clocks, ([k, c]) => k + c.shift).join(), what = () => JSON.stringify([ds.cseq, body.key, ds.chip, ds.ground, ds.q]);
    if (what() !== u.what) { u.has = dsHolds(body); u.what = what(); u.asked = null; }      // it may have dropped a ground the list has not
    dsBar(u, body, u.has);
    const asked = u.what + JSON.stringify([ds.open, ds.more, ds.hour]), held = u.at !== null && dsHeld(u), late = minute !== u.minute || clock !== u.clock;
    if (asked !== u.asked || (late && !held)) {
      if (!held) Object.assign(u, { at: now, minute: minute, clock: clock });     // a press in the list opens it in the order it stands in
      dsList(u, body, u.has, u.at);
      u.asked = asked;
      u.room = u.axis.node.clientWidth || u.room;
    }
    const span = ds.q ? DS_FOUND_MS : body.turn, step = dsStep(span, u.room);
    u.axis.put(now, span, step, 62 / u.room);
    for (const r of u.rows) r.put(r.x, now, span, step);
  }
  function dsBuild(d, live) {
    const u = ds.ui = { keys: {}, rows: [], ownRows: [], bodies: new Map(), room: 400, has: null, what: null, asked: null, at: null, minute: null, clock: null, root: h("div", "ds"), side: h("div", "ds__side"), main: h("section", "ds__main frame"), pick: h("section", "dsp frame"),
      about: h("section", "ds__about frame"), head: h("header", "ds__h"), own: h("div", "ds__own"), bar: h("div", "ds__bar"), list: h("div", "ds__list"), axis: dayAxis(), find: h("input", "") };
    u.scroll = h("div", "ds__scroll", u.list);
    u.hand = -Infinity;
    if (!dsAlone) dsHands(u);
    u.ax = h("div", "ds__ax", u.axis.node);
    u.findBox = h("label", "find__box otab__find dsp__find", icon("find"), u.find);
    u.side.append(u.pick, u.about);
    u.find.type = "text";
    u.find.placeholder = dsAlone ? "Find a place or town" : "A place or town, anywhere";
    u.find.setAttribute("aria-label", "Find a place or a town on any planet or moon");
    u.find.maxLength = 60;
    u.find.autocomplete = "off";
    u.find.spellcheck = false;
    u.find.addEventListener("input", () => { const q = u.find.value.trim(); if (q !== ds.q) dsSet({ q: q }, true); });
    u.find.addEventListener("keydown", (e) => { if (e.key === "Escape" && u.find.value) { e.stopPropagation(); u.find.value = ""; dsSet({ q: "" }, true); } });
    u.bar.addEventListener("keydown", (e) => { if (e.key === "Escape" && ds.hours) { e.stopPropagation(); dsHourOpen(); } });      // closes the hours, nothing picked
    u.list.addEventListener("click", dsOpenRegion);
    // it opens on: Nyx I's halls after "All halls"; the body the user is heading to, on, or has a job on; the last one picked here; Nyx I
    const s = ds.m.start;
    Object.assign(ds, { q: "", open: null, more: null, ground: null, hour: null, hours: false, body: ds.want ? DS_HOME : (s.why && s.body) || ds.picked || DS_HOME });
    if (ds.want) ds.chip = DS_HALLS;
    ds.want = false;
    if (ds.cstate === "none" || ds.cstate === "failed") dsFetch();
    if (window.ResizeObserver) new ResizeObserver(() => { if (ds.ui === u && u.root.isConnected) guarded("daylight", () => dsTick(nowMs())); }).observe(u.root);
    live.push((now) => dsTick(now));
    return u.root;
  }
  function vDaylight(m) {              // the message's part, clean, for the one block that is kept
    const clocks = new Map(), s = roObj(m.start) ? m.start : {};
    for (const [k, c] of Object.entries(roObj(m.clocks) ? m.clocks : {})) {
      if (!roObj(c)) continue;
      const t = roObj(c.trust) ? c.trust : {};
      clocks.set(k, { shift: num(c.shift_ms) ? c.shift_ms : 0, state: pkStr(t.state), text: pkStr(t.text) || "", unsure: t.state === "unchecked", err: num(t.err_min) ? Math.max(0, t.err_min) : 0 });
    }
    const rows = (Array.isArray(m.rows) ? m.rows : []).map((x) => {
      const p = dayPlace(x);
      return p && DAY_WHY.has(x.why) && pkStr(x.body) ? Object.assign(p, { why: x.why, job: x.why === "job" ? pkStr(x.job) : null, body: x.body, place: pkStr(x.place), noon: num(x.noon_ms) ? x.noon_ms : null, ground: pkStr(x.ground) }) : null;
    }).filter(Boolean).slice(0, DAY_ROWS);
    ds.m = { start: { body: pkStr(s.body), name: pkStr(s.name), why: pkStr(s.why) }, clocks: clocks, rows: rows };
    return [B("ds", "ds", null, dsBuild)];
  }
  // [alone: end]
  /* "All halls" (the Daylight panel's, the guild jobs'): this section, on Nyx I with the guild halls chosen, wherever the user is. */
  function dayAll(e) {
    let taken = false;
    if (busy || e.detail > 1) return;
    ds.want = true;                    // before the answer: the message with the view may come first
    change("/api/view", { view: "daylight" }, e.currentTarget, "The view", () => { taken = true; }, e).then(() => { if (!taken) ds.want = false; });
  }

  // ---------------------------------------------------------------- the guild jobs on Nyx I (plan T1127, stage P)
  /* board.guild (dashboard/STATE.md, "`guild`") and GET /api/guild: is the site at hand worth it, what shoots there and since
     when, the plan of this step; at a guild hall the jobs worth taking; and the highlights of the whole strategy. The words, the
     ratings and the turrets are the message's: this part words only its own labels, and what it does not know reads "?".
     - One helper, gjHear(), reads each message into `gjNow`, a clean copy; outside the game (RO_OFF_RULES) it is null.
     - gjPut() adds the blocks to a view's own, after dayPut(): `gj`, the job's panel ("Job site", gjPanel), which stands in the
       daylight panel's place in a job's view (its light, its trust, its buttons are the same functions; the light and the trust by
       the guild's own clock, gjDay(), so right wherever the user is; the buttons only while the daylight is the same planet's), and one line a site over
       it in Travel; `gjhall`, the board's list (gjHall), only while the strip's place is that hall; `gjwhole`, the highlights
       (gjWhole), in Contracts with nothing held: in play only whole and beside every row of the tracker's. Else they are a
       layer of the tables' kind ("guild", gjHome) behind the button in that view's head.
     - **The verdict** is one grammar in all three (gjRate): a shape and a word, never a color alone. A site's says how to go in,
       from the ship ("By air", harder or not) or on the ground (T1142); "Leave" is a job's. A job can have words of its own for
       the three (gjWords, T1256): Generator Strike's say whether to take the site.
     - **A job gone in for on foot** (`on_foot`, T1256) has no clock of the turrets: they do not see a man.
     - **A target the server never made** (T1138, a job's `missing`): the panel's first line under its head (gjWord), the message's words.
     - **Time rebuilds nothing.** The block's data holds what stands still. The clock's line (gjClock), as tall in every state, and
       the light are written live from `gjNow` and `gjShown`.
     - **What gives way** (GJ_CUT): the readings first, but on foot the card's record line and the plan's lines go for Vitals (freeFit). */
  const GJ_ICON = { green: "ok", yellow: "warn", red: "stop" }, GJ_WORD = { green: "By air", yellow: "By air, harder", red: "On the ground" }, GJ_LEAVE = "Leave";
  const GJ_CUT = Object.freeze({ room: 9.5, track: 7.9, standing: 7.8, hallJob: 7.7, plan: 7.2, open: 7.1, leave: 7.05, sizes: 7.04, way: 7.02, whole: 7, site: 6.95, record: 6.85, panel: 6.75, hall: 6.6 });
  const GJ_WAIT = "Wait";              // the verdict while the service waits for a target that was not made (a job's `missing`, soft)
  const GJ_LINES = 3, GJ_JOBS = 3, GJ_SITES = 4, GJ_LIST = 40;   // the plan's lines drawn at most; what is read of a message, at most
  const GJ_SECONDS = 60;               // the seconds count to here, then the words alone
  const GJ_JOB_VIEWS = new Set(["combat", "mission", "cargo"]);
  let gjNow = null;                    // the newest message's block, clean, or null
  const gjDay = () => (gjNow ? gjNow.day : null);   // the clock of the planet the jobs' sites are on, never `dayNow`'s: that is of the user's (T1149)
  const GJ_NO_LIGHT = Object.freeze({ state: null, changes: [] });   // a site with no clock to go by: "Light ?"
  let gjIdle = false;                  // no game runs: a view picked by hand keeps the rule's name
  let gjShown = [];                    // the sites the panel draws, from the newest block: what its live writers read
  const gw = { cat: null, cstate: "none", cerr: "", cseq: 0 };   // the highlights: fetched once, when first drawn (catFetch)

  const gjTexts = (x, most) => (Array.isArray(x) ? x.filter(pkStr).slice(0, most) : []);
  function gjTurrets(x) {              // [["FOS-M3", 1], ...], the largest first; [] none, null not known
    return Array.isArray(x) && x.every((t) => Array.isArray(t) && pkStr(t[0]) && Number.isInteger(t[1]) && t[1] > 0) ? x.slice(0, 8).map((t) => [t[0], t[1]]) : null;
  }
  function gjSite(x) {
    const p = dayPlace(x);
    return p && Object.assign(p, { rate: GJ_WORD[x.rate] ? x.rate : null, turrets: gjTurrets(x.turrets), open: Number.isInteger(x.open) && x.open >= 0 ? x.open : null, note: pkStr(x.note) });
  }
  function gjLead(x) {                 // what stands in the largest words of the job's card (PG-41): drop the job, or how the target is met
    const why = roObj(x) ? pkStr(x.why) : null, stop = !!why && x.level === "stop";
    return why && (!stop || pkStr(x.say)) ? { stop: stop, say: stop ? x.say : null, why: why } : null;
  }
  function gjMissing(x) {              // a target that was not made: `firm` (drop the job) or not yet sure
    return roObj(x) && (x.level === "firm" || x.level === "soft") && pkStr(x.say) ? { firm: x.level === "firm", say: x.say, act: pkStr(x.do) } : null;
  }
  function gjBoard(x) {                // the names on offer by how to go in, each group a phrase, names or null, and `why`, the reasons
    const names = (v) => { const xs = gjTexts(v, GJ_LIST); return xs.length ? xs : null; };
    return roObj(x) ? { go: pkStr(x.go) || names(x.go), harder: pkStr(x.harder) || names(x.harder), ground: pkStr(x.ground) || names(x.ground), leave: pkStr(x.leave), why: roObj(x.why) ? x.why : {} } : null;
  }
  function gjWords(x) {                // what each rating is called at this job: its own three words (by the groups of its board), or the page's
    return roObj(x) && pkStr(x.go) && pkStr(x.harder) && pkStr(x.ground) ? { green: x.go, yellow: x.harder, red: x.ground } : GJ_WORD;
  }
  function gjHear(b) {
    gjNow = null;
    gjIdle = !!b && roObj(b.view) && b.view.rule === "no_game";
    const g = b && !(roObj(b.view) && RO_OFF_RULES.has(b.view.rule)) && roObj(b.guild) ? b.guild : null;
    if (!g) return;
    const rows = (xs) => (Array.isArray(xs) ? xs.filter(roObj) : []), c = roObj(g.clock) ? g.clock : {}, l = roObj(g.hall) && pkStr(g.hall.name) ? g.hall : null;
    const secs = (x) => (num(x) && x >= 1 && x <= 30 ? Math.round(x) : null), fire = secs(c.fire_s) || secs(g.fire_s);
    const jobs = rows(g.jobs).slice(0, GJ_JOBS).map((j) => ({
      contract: pkStr(j.contract), name: pkStr(j.name), take: ["yes", "ok", "leave"].includes(j.take) ? j.take : null, prize: pkStr(j.prize), why: pkStr(j.why), rates: gjWords(j.words), foot: j.on_foot === true,
      rule: pkStr(j.rule), plan: gjTexts(j.plan, GJ_LINES), missing: gjMissing(j.missing), lead: gjLead(j.lead), sites: rows(j.sites).map(gjSite).filter(Boolean).slice(0, GJ_SITES) })).filter((j) => j.sites.length);
    const where = roObj(b.strip) && roObj(b.strip.where) ? b.strip.where.text : null;     // the log can go on naming a hall the user left
    gjNow = {
      jobs: jobs, more: num(g.more) && g.more > 0 ? Math.floor(g.more) : 0, fire: fire, day: dayClock(g.daylight),
      clock: num(c.in_ms) && Math.abs(c.in_ms) < 8e15 && fire ? c.in_ms : null,
      hall: l && l.name === where ? { name: l.name, leave: gjTexts(l.leave, GJ_LIST), tip: pkStr(l.tip),
        jobs: rows(l.jobs).filter((j) => pkStr(j.name)).slice(0, 12).map((j) => ({ name: j.name, prize: pkStr(j.prize), what: pkStr(j.what), board: gjBoard(j), rates: gjWords(j.words) })) } : null,
    };
  }

  // ---- the parts
  function gjRate(cls, rate, word) {   // the verdict: a shape and a word, always both; not rated: "?"
    return h("p", "gj__rate " + cls + " is-" + (rate || "q"), rate ? icon(GJ_ICON[rate]) : null, h("b", "", word || GJ_WORD[rate] || "?"));
  }
  function gjTur(ts) {                 // by the name on the ship's target display, its first part once
    if (!ts) return "Turrets ?";
    return ts.length ? ts.map(([n, c], i) => (c > 1 ? c + "\u00a0x\u00a0" : "") + (i ? n.replace(/^FOS-/, "") : n)).join(", ") : "No turret";
  }
  const gjTip = (n) => { n.title = n.textContent; return n; };
  const gjPrize = (s) => (s ? h("p", "gj__prize", "Prize: ", h("b", "", s)) : null);
  const gjButton = () => dayButton("gj__all pbtn--quiet", null, "Guild jobs", gjOpen);
  function gjWord(w) {                 // w: a job's `missing`, and `job`, its name where the panel is another job's
    return h("div", "gj__word " + (w.firm ? "is-red" : "is-yellow"), icon(w.firm ? "stop" : "warn"),
             h("p", "gj__say1", w.job ? w.job + ": " + w.say : w.say), w.act ? h("p", "gj__act", w.act) : null);
  }
  function gjVerdict(j, s) {           // the largest words of the panel, and the turrets beside them
    const leave = j.take === "leave", wait = j.take === "wait", harder = !leave && !wait && !!j.take && s.rate === "yellow";
    const w = j.rates, [word, beside] = w.yellow.split(", ");               // "By air, harder": the large word, and what stands beside it
    const big = leave ? gjRate("gj__big", "red", GJ_LEAVE) : wait ? gjRate("gj__big", "yellow", GJ_WAIT) : !j.take || (!s.rate && !s.turrets) ? null
      : s.rate === "red" ? gjRate("gj__big gj__big--two", "red", w.red.replace("On the", "On\u00a0the")) : gjRate("gj__big", s.rate, harder ? word : w[s.rate]);
    return h("div", "gj__v" + ((s.turrets || []).length > 2 ? " gj__v--many" : ""), big,
             h("div", "", leave ? h("p", "gj__this is-red", "this job") : harder && beside ? h("p", "gj__this is-yellow", beside) : null, gjTip(h("p", "gj__t" + (s.turrets ? "" : " is-q"), gjTur(s.turrets)))));
  }
  /* Since when turrets can shoot: one line, as tall in every state, written on the tick. A site with none says so. */
  function gjClock(s) {
    const n = h("div", "gj__clk"), fig = h("b", ""), cells = h("div", "gj__cells");
    cells.setAttribute("aria-hidden", "true");
    let was = null;
    return { node: n, put: (now) => {
      const fire = gjNow ? gjNow.fire : null, at = gjNow ? gjNow.clock : null, sec = at === null ? null : Math.max(0, Math.floor((now - at) / 1000));
      const st = s.turrets && !s.turrets.length ? "none" : sec === null ? "before" : sec < fire ? "run" : sec <= GJ_SECONDS ? "bad" : "long", key = st + " " + fire;
      if (key !== was) {
        was = key;
        const on = st === "run" || st === "bad" || st === "long", bad = on && st !== "run";
        n.className = "gj__clk" + (st === "none" ? " is-none" : bad ? " is-bad" : on ? " is-run" : "");
        cells.replaceChildren(...Array.from({ length: fire || 0 }, () => h("i", "")));
        cells.style.setProperty("--n", String(fire || 1));
        n.replaceChildren(...(st === "none" ? [icon("ok"), h("p", "gj__cw", "No turret here")]
          : st === "before" ? [icon("clock"), h("p", "gj__cw", "Turrets answer " + (fire ? "about " + fire + " s" : "soon") + " after ", h("b", "", "Entering Private Property"))]
          : [st === "long" ? null : h("p", "gj__sec", fig, "s"), icon(bad ? "stop" : "warn"),
             h("p", "gj__cw", !bad ? "Out by " + fire + " s" : s.turrets ? "Turrets are shooting" : "Turrets may be shooting"), cells].filter(Boolean)));
      }
      if (sec === null || st === "none") return;
      if (fig.textContent !== String(sec)) fig.textContent = String(sec);      // not setText: its line's height is held, so nothing is fitted again
      Array.from(cells.children).forEach((c, i) => c.classList.toggle("is-on", i < sec));
    } };
  }
  function gjPlan(rule, lines, note) { // the rule, then the lines, the last first to go; `data-give`: also for Vitals on foot (freeFit)
    const li = lines.map((x) => h("li", "", x)).concat(note ? [h("li", "is-note", icon("pin"), h("span", "", note))] : []);
    for (const n of li) { cut(n, GJ_CUT.plan); n.dataset.give = ""; }
    return rule || li.length ? h("div", "gj__plan", rule ? h("p", "gj__rule", rule) : null, li.length ? h("ol", "gj__steps", li) : null) : null;
  }
  /* Other sites, one line each: verdict, name, turrets and, in a job's view, the light (`from`: the first one's place in gjShown). */
  function gjRows(rows, more, live, from) {
    if (!rows.length) return null;
    const box = h("div", "gj__others" + (live ? "" : " gj__others--dark"));
    box.dataset.moreScope = "";
    rows.forEach((r, i) => {
      const lit = live ? h("span", "gj__lit") : null;
      box.appendChild(fresh(countRow(h("div", "gj__row", r.take === "leave" ? gjRate("", "red", GJ_LEAVE) : r.take && r.turrets ? gjRate("", r.rate, r.rates[r.rate]) : h("p", "gj__rate"),
        gjTip(h("p", "gj__rn", r.name, r.job ? h("i", "", " · " + r.job) : null)), gjTip(h("p", "gj__rt", gjTur(r.turrets))), lit), GJ_CUT.site), GJ_CUT.site));
      if (live) live.push((now) => {
        const p = gjShown[from + i], c = gjDay();
        if (p) setText(lit, c ? dayWords(dayLight(p, now, c.turn), now, c.unsure).text : "Light ?");
      });
    });
    box.appendChild(moreLine("p", "day__more", "below", more));
    return box;
  }

  // ---- the panel with a job held. Its drawing is this one function and the style sheet's "the job's panel"
  /* d: { job, prize, take ("wait": its target is not made yet), still (then no clock of the turrets, till it runs; at a job on foot never one), rates (gjWords), rule, plan, words (gjWord's), sites (the first is the one at hand), more, day: the light's trust (or null) and the daylight's buttons, null in a jump, travel } */
  function gjPanel(d, live) {
    const s = d.sites[0], rest = d.sites.slice(1), words = d.words.map(gjWord);
    if (d.travel) {                    // in a jump: a line a site, no clock and no plan yet
      return cut(h("section", "", h("div", "day__h", gjTip(h("h2", "cap gj__cap", d.job)), gjPrize(d.prize), gjButton()), words,
        d.take === "leave" && d.rule ? cut(h("p", "gj__why", d.rule), GJ_CUT.plan) : null, gjRows(d.sites, d.more, null, 0)), GJ_CUT.panel);
    }
    const day = d.day, trust = day.trust ? h("p", "day__trust", h("span", "", day.trust.say)) : null;
    if (trust && day.trust.text) trust.title = day.trust.text;
    const head = h("div", "day__h", h("h2", "cap", "Job site"), gjPrize(d.prize), gjButton(), dayButton("day__all pbtn--quiet", null, "All halls", dayAll), trust, dayAsk(day));
    const under = [s.sub, s.open !== null ? s.open + (s.open === 1 ? " guard spot outdoors" : " guard spots outdoors") : null].filter(Boolean).join(" · ");
    const lead = dayLead({ name: s.name, why: "job", job: null, sub: null }), clock = gjClock(s);
    live.push((now) => { const c = gjDay(); if (gjShown[0]) lead.put(c ? gjShown[0] : GJ_NO_LIGHT, now, c ? c.turn : 0, !!c && c.unsure); });
    live.push(clock.put);
    const room = Math.max(1, GJ_LINES - Math.max(0, rest.length - 1));       // three lines, one less for each site past the second
    return cut(h("section", "", head, words, h("div", "gj__body",
      h("div", "gj__l", h("div", "gj__top", h("div", "gj__site", gjTip(h("p", "gj__n", s.name)), under ? gjTip(h("p", "gj__s", under)) : null, gjVerdict(d, s)),
                          h("div", "gj__light", ...lead.node.lastElementChild.childNodes)), d.still ? null : clock.node),
      h("div", "gj__r", gjPlan(d.rule, d.plan.slice(0, s.note ? room - 1 : room), s.note), gjRows(rest, d.more, live, 1)))), GJ_CUT.panel);
  }

  // ---- the board's names by verdict, each a shape and a word, then the names and the reason as one text
  function gjGroups(g, rates, how) {
    const rows = g ? [["green", g.go, g.why.go, rates.green], ["yellow", g.harder, g.why.harder, rates.yellow], ["red", g.ground, g.why.ground, rates.red], ["red", g.leave, null, GJ_LEAVE]].filter(([, x]) => x) : [];
    const why = (s) => (pkStr(s) ? h("span", "gj__for", s) : null);
    return h("dl", "gj__groups", rows.map(([r, x, w, word]) => [h("dt", "", gjRate("", r, word)), h("dd", "gj__say", typeof x === "string" ? x : x.join(", "), why(w))]), how && how.length ? [h("dt", "gj__how", "How"), h("dd", "gj__pl", how.map((x) => cut(h("p", "", x), GJ_CUT.plan)))] : null);
  }
  const gjLeave = (names) => h("p", "gj__foot", gjRate("", "red", GJ_LEAVE), h("span", "", names.join(", ")));
  // The hall's list. Its arrangement is this one function and the style sheet's "the board's list". d: { jobs, leave, tip, own: the view is for it }
  function gjHall(d) {
    /* the tip goes first, then the jobs to leave, then a job at a time, the last first ("+N more"), and with the first one the list.
       */
    const at = d.own ? GJ_CUT.hall : GJ_CUT.hallJob;
    const s = h("section", "", h("div", "day__h", h("h2", "cap", "At this board, in this order"), gjButton()),
      h("ol", "gj__jobs", d.jobs.map((j, i) => { const n = h("li", "gj__job", h("div", "gj__jh", h("h3", "gj__jn", j.name), gjPrize(j.prize), j.what ? h("p", "gj__what", j.what) : null), gjGroups(j.board, j.rates)); return !i ? n : d.own ? countRow(n, at) : fresh(countRow(n, at), at); })),
      moreLine("p", "day__more", "below", 0),
      d.leave.length ? cut(gjLeave(d.leave), at + 0.05) : null, d.tip ? cut(h("p", "gj__foot", icon("clock"), h("span", "", d.tip)), at + 0.07) : null);
    s.dataset.moreScope = "";
    return d.own ? cut(s, at) : fresh(s, at);     // under a panel it does not come back while a line of the plan is out
  }

  // ---- the highlights: one screen of the whole strategy (GET /api/guild); the long guide is SC Guide's
  function gjModel(a) {                // the route's answer, clean, or null
    if (!roObj(a) || !Array.isArray(a.jobs)) return null;
    const o = roObj(a.opening) ? a.opening : {}, w = roObj(a.way_in) ? a.way_in : {}, t = roObj(o.turrets) ? o.turrets : {};
    const jobs = a.jobs.filter((j) => roObj(j) && pkStr(j.name)).slice(0, GJ_LIST);
    return { rev: pkStr(a.rev), halls: (Array.isArray(a.halls) ? a.halls : []).filter((x) => roObj(x) && pkStr(x.name)).slice(0, 2).map((x) => ({ name: x.name, say: pkStr(x.say) })), way: { title: pkStr(w.title), lines: gjTexts(w.lines, 8), sizes: [] }, title: pkStr(o.title), lines: gjTexts(o.lines, 8), standing: pkStr(a.standing),
             sizes: Object.keys(t).filter((k) => /^\d{1,2}$/.test(k) && roObj(t[k]) && pkStr(t[k].do)).sort((x, y) => x - y).slice(0, 8).map((k) => ({ name: "FOS-M" + k, order: t[k].do, reach: pkStr(t[k].reach) })),
             jobs: jobs.filter((j) => j.take === "yes").map((j) => ({ name: j.name, prize: pkStr(j.prize), runs: pkStr(j.runs), board: gjBoard(j.board), rates: gjWords(j.words), how: gjTexts(j.how, 4) })),
             leave: Array.from(new Set(jobs.filter((j) => j.take === "leave").map((j) => j.name))) };
  }
  function gjEnsure() {                // fetched when first drawn, once a page: a new service loads the page again
    if (gw.cstate === "none") catFetch(gw, "/api/guild", gjModel, "the answer was not the guild jobs", () => {
      if (gw.cstate === "loading") return;                                   // the caller is drawing it
      pkDraw();
      renderView(payload && roObj(payload.board) ? payload.board : null);
    });
  }
  function gjWay(g, lines, block) {    // the way in, and the opening by air: a title, a card a size of turret where it has them, its lines; the levels they go at (null: with the block)
    return g.title && (g.lines.length || g.sizes.length) ? cut(h("section", "gj__open", h("h2", "cap", g.title),
      g.sizes.length ? h("div", "gj__sizes", g.sizes.map((t) => { const bad = t.order === GJ_WORD.red; return h("div", "gj__size" + (bad ? " is-red" : ""), h("p", "gj__sn", t.name), h("p", "gj__sd", bad ? icon("stop") : null, t.order), t.reach ? h("p", "gj__sr", t.reach) : null); })) : null,
      h("ol", "gj__steps", g.lines.map((x) => (lines ? cut(h("li", "", x), lines) : h("li", "", x))))), block) : null;
  }
  function gjWhole(d, close) {
    const head = h("div", "day__h", h("h2", "gj__title", "Guild jobs on Nyx I"), h("p", "gj__s", "The highlights"), close || null), g = gw.cat;
    if (d.state !== "held" || !g) {
      return h("section", "", head, h("p", "gj__foot", d.state === "failed" ? icon("warn") : null, h("span", "", d.state === "failed" ? "They could not be read: " + d.err : "Reading them"),
        d.state === "failed" ? dayButton("gj__again", null, "Try again", (e) => { if (e.detail > 1) return; gw.cstate = "none"; gjEnsure(); pkDraw(); }) : null));
    }
    return h("section", "", head,
      g.halls.length ? h("dl", "gj__to", g.halls.map((x, i) => [h("dt", "", i ? "Dark there" : "Fly to"), h("dd", "", h("b", "", x.name), x.say ? h("span", "", x.say) : null)])) : null,
      gjWay(g.way, null, GJ_CUT.way), gjWay(g, GJ_CUT.open, GJ_CUT.sizes),
      h("ol", "gj__jobs", g.jobs.map((j) => h("li", "gj__job", h("div", "gj__jh", h("h3", "gj__jn", j.name), j.prize ? h("p", "gj__prize", h("b", "", j.prize)) : null, j.runs ? h("p", "gj__what", j.runs) : null), gjGroups(j.board, j.rates, j.how)))),
      g.standing ? cut(h("p", "gj__foot", h("span", "cap", "For standing"), h("span", "", g.standing)), GJ_CUT.standing) : null, g.leave.length ? cut(gjLeave(g.leave), GJ_CUT.leave) : null,
      h("p", "gj__foot gj__full", icon("doc"), h("span", "", "The full guide is in SC Guide: Plans, ", h("b", "", "Mercenary Guild strategy"))));
  }
  const gjState = () => ({ state: gw.cstate, err: gw.cerr, rev: gw.cat && gw.cat.rev });

  /* A view's blocks with the guild jobs among them (the comment at the top). The job of a job's view is the one of its own
     contract: with none in the block (a job elsewhere, or more than three guild jobs held) the daylight panel stays as it is. */
  function gjPut(name, m, list) {
    if (!Array.isArray(list)) return list;
    const out = list.filter(Boolean), at = (k) => out.findIndex((b) => b.key === k), clock = gjDay(), unsure = clock && clock.unsure ? " day--unsure" : "";
    const here = dayNow && dayNow.panel && (!clock || dayNow.key === clock.key) ? dayNow : null;     // the daylight, while it is of the same planet
    const inJob = GJ_JOB_VIEWS.has(name), id = inJob && roObj(m.contract) ? pkStr(m.contract.id) : null, jobs = gjNow ? gjNow.jobs : [];
    const own = name === "travel" ? jobs[0] : id ? jobs.find((j) => j.contract === id) : null;
    const foot = () => { const i = out.findIndex((b) => b.key === "ctl" || b.key === "hands"); return i >= 0 ? i : out.length; };
    if (own) {
      const sites = own.sites.map((s) => [s, own, null]).concat(jobs.filter((j) => j !== own).map((j) => [j.sites[0], j, j.name]));
      gjShown = sites.map(([s]) => s);
      const leave = own.take === "leave", wait = !!own.missing && !own.missing.firm, main = name === "combat" ? out[at("main")] : null;
      const d = { travel: !inJob, job: own.name, prize: own.prize, take: wait ? "wait" : own.take, still: own.foot || (wait && !gjNow.clock), rates: own.rates, rule: wait ? null : leave ? own.why : own.rule, plan: wait ? [] : own.plan, more: gjNow.more,
                  words: [own].concat(jobs.filter((j) => j !== own)).filter((j) => j.missing).map((j) => Object.assign({ job: j === own ? null : j.name }, j.missing)),
                  sites: sites.map(([s, j, title], i) => ({ name: s.name, sub: s.sub, rate: s.rate, turrets: s.turrets, open: s.open, note: wait && !i ? null : s.note, take: j.take, rates: j.rates, job: title })),
                  day: inJob ? { trust: clock && clock.trust, ask: here ? here.ask : [], away: !here || !here.rows.length || here.rows[0].why !== "here" } : null };
      if (main && main.data && main.data.brief) out[at("main")] = Object.assign({}, main, { data: Object.assign({}, main.data, { brief: null }) });   // it says less than the panel
      const card = own.lead ? out.findIndex((b) => b.data && (b.key === "main" ? roObj(b.data.contract) || roObj(b.data.c) : false)) : -1;
      if (card >= 0) {
        const k = roObj(out[card].data.contract) ? "contract" : "c";
        out[card] = Object.assign({}, out[card], { data: Object.assign({}, out[card].data, { [k]: Object.assign({}, out[card].data[k], { lead: own.lead }) }) });
      }
      const day = at("day"), blk = B("gj", "gj frame" + unsure, d, gjPanel);
      if (day >= 0) out.splice(day, inJob ? 1 : 0, blk); else out.splice(inJob ? foot() : at("dest") + 1, 0, blk);
    }
    const open = name === "contracts" && !(Array.isArray(m.held) && m.held.some(roObj)) && !roObj(m.carried), l = gjNow ? gjNow.hall : null;
    let first = open;                  // does the tracker give way?
    if (l && l.jobs.length && (inJob || name === "now" || name === "contracts")) {
      const i = name === "now" ? at("top") + 1 : name === "contracts" ? at("cols") : at("gj") >= 0 ? at("gj") + 1 : at("day") >= 0 ? at("day") : foot();
      out.splice(i, 0, B("gjhall", "gj gj--hall frame" + (inJob ? " gj--tight" : ""), { jobs: l.jobs, leave: l.leave, tip: l.tip, own: !inJob }, gjHall));
    } else if (open) {
      /* The tracker gives way to them with no game running, for that is when they are read, and where it has no row to show;
         but only once there is something to read. In play its rows come first: the highlights stand only where they fit whole
         beside all the view has. Where they are not drawn they are behind the head's button, which the style sheet hides while they are. */
      const bare = ![m.last, m.ended].some((g) => roObj(g) && Array.isArray(g.rows) && g.rows.some(roObj));
      gjEnsure();
      first = (gjIdle || bare) && gw.cstate === "held";
      out.splice(at("cols"), 0, B("gjwhole", "gj gj--whole frame", Object.assign(gjState(), { first: first }), (d) => (d.first ? cut(gjWhole(d), GJ_CUT.whole) : fresh(gjWhole(d), GJ_CUT.room))));
    }
    if (name === "contracts" && at("gjhall") < 0 && at("head") >= 0) {
      const c = out[at("head")];
      out[at("head")] = Object.assign({}, c, { cls: c.cls + " gj-head", build: (d, live) => { const n = c.build(d, live); n.appendChild(gjButton()); return n; } });
    }
    /* What goes before the list and the highlights: in Contracts the tracker's groups of ended contracts, in Now at a hall the
       place's record and its rocks (their own levels are lower: the list would lose its last jobs for them). */
    for (const [k, level] of first ? [["cols", GJ_CUT.track]] : name === "now" && at("gjhall") >= 0 ? [["site", GJ_CUT.record], ["duo", GJ_CUT.record]] : []) {
      const i = at(k), c = out[i];
      if (c) out[i] = Object.assign({}, c, { cls: (c.cls || "") + " gj-under", build: (d, live) => cut(c.build(d, live), level) });
    }
    return out;
  }

  /* The highlights over the view: the tables' layer (kind "guild"), built when it opens and again only when the answer comes. */
  let gjLayerKey = null;
  function gjHome(root) {
    const d = gjState(), key = JSON.stringify(d);
    if (root.firstChild && gjLayerKey === key) return;
    gjLayerKey = key;
    const had = root.contains(document.activeElement), close = dayButton("day__close", "x", "Close", (e) => { if (e.detail < 2) gjClose(); }), s = gjWhole(d, close);
    s.className = "gj gj--whole frame";
    root.replaceChildren(s);
    if (had) close.focus({ preventScroll: true });
  }
  function gjOpen(e) {
    if (e && e.detail > 1) return;
    pk.layer = "guild";
    gjEnsure();
    pkDraw();
    const b = ui.layer.querySelector(".day__close");
    if (b) b.focus({ preventScroll: true });
  }
  function gjClose() {
    if (pk.layer !== "guild") return;
    pk.layer = null;
    pkDraw();
    const b = ui.host.querySelector(".gj__all");
    if (b && b.offsetParent) b.focus({ preventScroll: true });
  }

  /* Escape closes them, but not from inside the terminal (its program's key), nor with a pop-up open over them. */
  function gjEscape(e) {
    if (pk.layer === "guild" && !tm.el.contains(e.target) && !document.querySelector("dialog[open]")) gjClose();
  }

  // ---------------------------------------------------------------- the free space of the live views
  /* Plan T1049 section 5.5, stage EP3. A live view's model may carry `free`: sections of the Ship and Me pages, each a
     block of its own after everything of the view's (freeBlocks), standing at the region's foot while there is room.
     The block's data is the section's shape; its values are written live, as on the pages, so a value moves nothing.
     They have no `data-cut`: fit()'s general pass never sees them. freeFit() stands before it and gives them up first,
     the last one first. **What it keeps: after it, either no free block is drawn or the view does not overflow, and no
     block of the view's own stands anywhere but where it stands without them.** One exception (the lead's ruling, Dec
     19): `.empty`, the words that say there is nothing to show, gives up the height it stretched to; the words keep their
     size and their lines, in the middle of the room that is left.
     **On foot a guild job makes room for Vitals** (plan T1127, R14): where Vitals does not fit beside the job's panel, the
     contract card's record line (it says less than the panel) and then the plan's lines (`data-give`, gjPlan), the last first,
     are hidden (`is-given`) until it does; where that does not help they all stay. In a job's view with no contract the
     daylight panel's halls go for it the same way, the last first (Vitals stays there: the user, Dec 23).
     **No flicker**: the decision stands until the view's shape moves (its name, its region's size, its own blocks' data,
     the free nodes); a block that was not drawn at the last one must fit with 48 px to spare (`.is-back`'s margin, for
     the measure alone). */
  const FREE = "free-";
  const isFree = (key) => key.startsWith(FREE);
  let freeNow = null;                  // the newest model's free sections, { stale, by: key -> section }, what the live writers read
  let freeWas = null;                  // the last decision: { keys, sig, nodes, drawn }
  function freeBlocks(m, list) {
    const f = m.free;
    if (!roObj(f) || m.unavailable || !Array.isArray(list)) return list;
    const by = new Map();
    for (const s of sxSections(f)) if (!by.has(sxName(s.key))) by.set(sxName(s.key), s);
    freeNow = { stale: f.stale === true, by: by };
    return list.concat(Array.from(by, ([k, s]) => B(FREE + k, "blk--free", Object.assign(sxShape(s), { tier: 1 }), (d, live) => {
      const page = sxPage([d], { step: "m" });
      live.push(() => { if (freeNow.by.has(k)) page.put([freeNow.by.get(k)], freeNow.stale); });
      return page.node;
    })));
  }
  function freeFit() {
    const all = Array.from(host.blocks), free = all.filter(([k]) => isFree(k)), own = all.filter(([k]) => !isFree(k));
    const back = () => { for (const n of ui.host.querySelectorAll(".is-given")) n.classList.remove("is-given"); };
    if (!free.length) { freeWas = null; back(); return; }
    const nodes = free.map(([, blk]) => blk.node), keys = [host.name].concat(free.map(([k]) => k)).join(" ");
    const sig = [ui.view.clientWidth, ui.view.clientHeight].concat(own.map(([k, blk]) => k + "\u0001" + blk.json)).join("\u0002");
    const was = freeWas && freeWas.keys === keys ? freeWas : null;      // another view, or seat to foot: none was drawn
    if (was && was.sig === sig && nodes.every((n, i) => n === was.nodes[i]) && !(was.drawn && overflows())) return;
    for (const n of nodes) { n.classList.add("is-cut"); n.classList.remove("is-foot", "is-back"); }
    back();
    // the host is as tall as its region while all of it fits, to the pixel (overflows() lets one pass)
    const tall = (n) => n.getBoundingClientRect().height / drawnScale();
    const place = () => [tall(ui.host)].concat(...own.map(([, blk]) => [blk.node.getBoundingClientRect().top / drawnScale(), blk.node.classList.contains("empty") ? 0 : tall(blk.node)]));
    let drawn = 0, at = null;
    const put = (n) => {
      n.classList.remove("is-cut");
      n.classList.toggle("is-foot", !drawn);
      n.classList.toggle("is-back", !was || drawn >= was.drawn);
      sxFigures(n);
      const fits = !overflows() && place().every((x, i) => Math.abs(x - at[i]) < 0.05);
      n.classList.remove("is-back");
      if (fits) { drawn++; return true; }
      n.classList.add("is-cut");
      n.classList.remove("is-foot");
      return false;
    };
    const first = () => { if (overflows()) return false; at = place(); return put(nodes[0]); };
    const q = (s) => Array.from(ui.host.querySelectorAll(s)).reverse();
    const give = free[0][0] !== FREE + "vitals" ? [] : host.blocks.has("gj") ? q(".contract__brief").concat(q("[data-give]"))
      : GJ_JOB_VIEWS.has(host.name) ? q(".day__row--hall") : [];
    let on = first();
    for (const n of on ? [] : give) { n.classList.add("is-given"); on = first(); if (on) break; }
    if (on) for (const n of nodes.slice(1)) { if (!put(n)) break; } else back();
    freeWas = { keys: keys, sig: sig, nodes: nodes, drawn: drawn };
  }

  /* Drop the least important blocks until the view fits its region (never on the tick): the
     highest `data-cut` first, later ones before earlier ones (a list's rows with `data-drop` in
     that order instead); then put back, most important first, any dropped block the view has room
     for after all (dropping it did not help), a counted row only next to its list's drawn rows. A
     kind of line (`data-group`) is one unit in both passes, and the kinds are one run. A block with
     `data-shrink` (the controls block) has type steps (`data-steps`, CTL_STEPS), each a unit at the
     `data-shrink` level (CTL_SHRINK, above every `data-cut`): taking one writes `data-step="N"` on the
     block and the stylesheet re-scopes its type tokens; a block's steps are taken largest first and
     are one run, tried back last in the second pass, the smallest first (PG-14). A block of
     the view left with nothing to draw takes no room (hollow()). When something stays dropped, the
     view's bottom padding may give up to SNUG_PX so that a dropped block or line comes back whole, and
     never gives for nothing (T524). A spare block (spare(): Mining's ground strip) goes before everything and comes back
     last: every other block and line stands as it does without it, and only the controls' text may be smaller for it, as
     they shrink before anything gives way (PG-14; T1139). */
  const SNUG_PX = 8;                   // the most the view's bottom padding gives (24 px to 16; the lead, Dec 9)
  function fit() {
    const handsAt = handsBeforeFit();                                  // the hands block's held height, the chips' level
    const cuts = Array.from(ui.host.querySelectorAll("[data-cut]"));   // in the page's order
    for (const n of cuts) n.classList.remove("is-cut");
    for (const b of ui.host.querySelectorAll(":scope > .is-hollow")) b.classList.remove("is-hollow");
    ui.view.style.paddingBottom = "";                                  // the snug pass's, worked out afresh
    const shrinks = Array.from(ui.host.querySelectorAll("[data-shrink]"));
    for (const b of shrinks) delete b.dataset.step;                    // every fit measures from the block's own size
    uncap();                                                           // PG-15's cap is worked out afresh (capBelow)
    // the figures are sized with every block drawn: a card the last fit dropped is measured too, so
    // it comes back stepped down with its row, not at the stylesheet's size past its column (T343 fix1)
    fitFigures();
    fitText();
    capBelow();
    writeMore();
    ui.view.classList.remove("is-over");
    freeFit();                         // the free blocks first: past here none is drawn, or the view does not overflow
    // a row's "+N more" line is written before each measure, so the room it takes is counted
    const mark = (n, on) => {
      n.classList.toggle("is-cut", on);
      hollow(n.closest(".blk"));
      if (n.dataset.row !== undefined || n.dataset.sx !== undefined) writeMore();
    };
    if (host.name !== "reference" && overflows()) {            // the reference scrolls its own rows
      // Each block's place in the page, except that a list's rows with `data-drop` share out their
      // places by it, 0 taking the last: they are next to each other among the blocks (no block sits
      // inside a row), so nothing else moves, and at one `data-cut` they still go before the pane
      // that holds them, which comes earlier in the page (T149, review T147 F1).
      const at = new Map(cuts.map((n, i) => [n, i]));
      const lists = new Map();
      for (const n of cuts) {
        if (n.dataset.drop === undefined) continue;
        if (!lists.has(n.parentNode)) lists.set(n.parentNode, []);
        lists.get(n.parentNode).push(n);
      }
      for (const rows of lists.values()) {
        const places = rows.map((n) => at.get(n));
        rows.slice().sort((a, b) => +a.dataset.drop - +b.dataset.drop).forEach((n, k) => at.set(n, places[places.length - 1 - k]));
      }
      // a type step: {step, block, size, prev (the size before it, null for the first), k, level}
      const steps = [];
      for (const b of shrinks) {
        const sizes = (b.dataset.steps || "").split(/\s+/).filter(Boolean);
        sizes.forEach((s, k) => steps.push({ step: true, block: b, size: s, prev: k ? sizes[k - 1] : null, k: k, level: +b.dataset.shrink }));
      }
      const lv = (x) => (x.step ? x.level : +x.dataset.cut);
      const pos = (x) => (x.step ? (at.has(x.block) ? at.get(x.block) : -1) : at.get(x));
      // the highest level first; at one level a block's own steps in their order (the largest first),
      // anything else later before earlier
      const order = cuts.concat(steps).sort((a, b) => (lv(b) - lv(a))
        || (a.step && b.step && a.block === b.block ? a.k - b.k : pos(b) - pos(a)));
      // A unit of the fit: one block, a kind of line (`data-group`: a Mining card's SELL, FOUND,
      // CRAFTS, QUALITY, MOST), every element of it in the view, dropped in one step and put back
      // in one step (plan T277 §4.6, "The second pass"): no card keeps a line its neighbour lost;
      // or one type step of a block that shrinks.
      const unitOf = (n) => (n.step || n.dataset.group === undefined ? [n]
        : cuts.filter((g) => g.dataset.group === n.dataset.group));
      const isStep = (u) => !!u[0].step;
      const isKind = (u) => !isStep(u) && u[0].dataset.group !== undefined;
      const setStep = (x, on) => {
        const s = on ? x.size : x.prev;
        if (s) x.block.dataset.step = s; else delete x.block.dataset.step;
      };
      const markUnit = (u, on) => { for (const g of u) if (g.step) setStep(g, on); else mark(g, on); };
      const dropped = [];
      for (const n of order) {
        if (!n.step && n.classList.contains("is-cut")) continue; // went with its kind
        const u = unitOf(n);
        markUnit(u, true);
        dropped.push(u);
        if (!overflows()) break;
      }
      // A counted row's run: its list, and the side of the current objective it is on. Once a row of
      // a run stays cut, the rows of the run dropped before it (further from the drawn ones) stay cut
      // too, so the cut rows stay one run beside the list's "+N more" line: a short row put back above
      // a taller cut one left a gap, with "N more above" over a drawn row (T149, review T147 F2).
      const held = new Map();
      const runOf = (n) => {
        const now = n.parentNode.querySelector(":scope > .obj--now");
        return !now ? "all" : n.compareDocumentPosition(now) & Node.DOCUMENT_POSITION_FOLLOWING ? "above" : "below";
      };
      const hold = (n) => {
        if (n.dataset.row === undefined) return;
        if (!held.has(n.parentNode)) held.set(n.parentNode, new Set());
        held.get(n.parentNode).add(runOf(n));
      };
      const isHeld = (n) => n.dataset.row !== undefined && held.has(n.parentNode) && held.get(n.parentNode).has(runOf(n));
      // The kinds of line are one run too, as a list's rows are: once a kind stays dropped, every
      // kind dropped before it stays dropped and is not tried, so what the cards show is always a
      // leading part of SELL, CRAFTS, FOUND, QUALITY, MOST (NP-R46).
      // A block's type steps are one run as well (taken first, so tried back last, the smallest
      // first): once one stays, the steps taken before it stay, and the text never grows out of order.
      // A block a view gained from the tables (stage P5, `data-fresh`) is the first to go and does not come
      // back while anything more important stays dropped (NP-R22): it is tried back last, so it is skipped
      // once any block or line has stayed dropped.
      let kindHeld = false, anyHeld = false;
      const stepHeld = new Set();
      const isFresh = (u) => !isStep(u) && u[0].dataset.fresh !== undefined;
      // A spare block (`data-spare`, T1139) is left to the last pass: put back here it took the room of a line with a
      // higher level (the readings list's foot, two picks), or of the SELL line the snug pass puts back (three).
      const isSpare = (u) => !isStep(u) && u[0].dataset.spare !== undefined;
      const holdUnit = (u) => {
        if (isStep(u)) { stepHeld.add(u[0].block); return; }
        anyHeld = true;
        hold(u[0]);
        if (isKind(u)) kindHeld = true;
      };
      const putBack = (from, gainsOnly) => {         // gainsOnly: the snug pass's (below)
        for (let i = from; i >= 0; i--) {
          const u = dropped[i];
          if (gainsOnly && (isStep(u) || !u[0].classList.contains("is-cut"))) continue;
          if (isStep(u) ? stepHeld.has(u[0].block) : isKind(u) ? kindHeld : isHeld(u[0])) continue;
          if (isSpare(u) || isFresh(u) && anyHeld) continue;
          markUnit(u, false);
          if (overflows()) {
            markUnit(u, true);
            holdUnit(u);
          }
        }
      };
      if (dropped.length) holdUnit(dropped[dropped.length - 1]);
      putBack(dropped.length - 2);
      // The snug pass (T524): with the view's bottom padding given up to SNUG_PX, the blocks and lines
      // still dropped are tried back once more, the most important first, with the same runs (the last
      // one dropped tried too). It only adds: nothing drawn is dropped and no type step is taken or
      // given back, so the controls' text keeps the size the pass above left it at (PG-14). The padding
      // stays given only when one comes back, and then gives no more than it must: it is raised again
      // a pixel at a time while the view still fits. A view that overflows with everything dropped (a
      // plain tab too small) is left alone.
      if (dropped.length && !overflows()) {
        const base = parseFloat(getComputedStyle(ui.view).paddingBottom) || 0;
        const give = Math.min(SNUG_PX, base);
        const wasCut = cuts.filter((n) => n.classList.contains("is-cut") && n.dataset.spare === undefined);
        const raise = () => {
          for (let px = base - give + 1; px <= base; px++) {
            ui.view.style.paddingBottom = px + "px";
            if (overflows()) { ui.view.style.paddingBottom = (px - 1) + "px"; break; }
          }
          if (parseFloat(ui.view.style.paddingBottom) >= base) ui.view.style.paddingBottom = "";
        };
        if (give > 0 && wasCut.length) {
          held.clear(); stepHeld.clear(); kindHeld = false; anyHeld = false;
          ui.view.style.paddingBottom = (base - give) + "px";
          putBack(dropped.length - 1, true);
          if (wasCut.some((n) => !n.classList.contains("is-cut"))) raise();
          else ui.view.style.paddingBottom = "";
        }
        // The spare blocks (T1139), the rest standing as it will: each in the room left, with the padding's SNUG_PX, then with
        // the type steps not yet taken, the largest first; where that is not enough all of it is given back.
        for (const u of dropped.filter(isSpare)) {
          const pad = ui.view.style.paddingBottom, had = shrinks.map((b) => b.dataset.step);
          ui.view.style.paddingBottom = (base - give) + "px";
          markUnit(u, false);
          for (const x of steps) {
            if (!overflows()) break;
            if ((x.block.dataset.step || null) === x.prev) setStep(x, true);      // the next one: those taken are passed by
          }
          if (!overflows()) { raise(); continue; }
          markUnit(u, true);
          shrinks.forEach((b, i) => { if (had[i] === undefined) delete b.dataset.step; else b.dataset.step = had[i]; });
          ui.view.style.paddingBottom = pad;
        }
      }
      // a drop can widen a lead's line (a pane gone from beside the contract card): it takes back the
      // steps that now fit, once, with no height pass after it (plan T390 §5, "With the height pass")
      growLeads();
      capBelow();                      // a lead grown back may stand as large as the objective again
      ui.view.classList.toggle("is-over", overflows());
    }
    sxFigures(ui.host);                // at the step the pass chose; it moves no height (below, the status pages)
    handsAfterFit(handsAt);
  }
  /* A row of large figures (the Mining view's scan readings) shares one size: the stylesheet's,
     or less when one of them is wider than its column, never under 18 px. A row is every card that
     stands in one row of the cards (two full cards side by side, two or three half cards: one top
     in one `.ores__cards`), so the cards of a row step down together (plan T277 §7 item 13; review
     T343 F-figs); a card alone in its row, or readings outside a card, are a row of their own. */
  function fitFigures() {
    const all = Array.from(ui.host.querySelectorAll(".reads"));
    for (const r of all) for (const n of r.querySelectorAll(".read__fig")) n.style.fontSize = "";
    const rows = [];                   // [{box, top, figs}], read after every size is reset
    for (const r of all) {
      const card = r.closest(".ores__cards > .ore");
      const box = card && card.offsetParent ? card.parentNode : r;        // a card not drawn: a row of its own
      const top = card ? card.offsetTop : 0;                               // layout px: no screen scale in it
      let row = rows.find((x) => x.box === box && Math.abs(x.top - top) <= 1);
      if (!row) rows.push(row = { box: box, top: top, figs: [] });
      row.figs.push(...r.querySelectorAll(".read__fig"));
    }
    for (const { figs } of rows) {
      if (!figs.length) continue;
      let ratio = 1;
      for (const n of figs) if (n.clientWidth > 0 && n.scrollWidth > n.clientWidth) ratio = Math.min(ratio, n.clientWidth / n.scrollWidth);
      if (ratio < 1) {
        const fs = parseFloat(getComputedStyle(figs[0]).fontSize) || 18;
        for (const n of figs) n.style.fontSize = Math.max(18, Math.floor(fs * ratio)) + "px";
      }
    }
  }
  /* The leads (lead(), plan T390 §5), fitted once per fit() with every block drawn, before the height
     pass. Each starts from the stylesheet (its own size, its built lines, no cut mark); one that is not
     whole takes the next smaller step of its ladder (its own size, then each `--t-*` token under it
     and not under its role's floor, all read on the element, so a region's larger tokens apply), then
     its extra lines at the floor, and only then is cut and marked (`data-cut-text`; the whole text
     stays in its title). A lead not drawn is skipped and sized at the next fit that draws it. The
     ladder is kept in `data-ladder`. */
  function fitText() {
    for (const n of ui.host.querySelectorAll(".lead")) {
      const role = LEADS[n.dataset.lead], built = +n.dataset.built || 1;
      n.style.fontSize = ""; n.dataset.lines = String(built); delete n.dataset.cutText;
      if (!role || !n.offsetParent || !n.textContent) continue;        // not drawn, or nothing to fit
      const cs = getComputedStyle(n), own = parseFloat(cs.fontSize);
      const floor = parseFloat(cs.getPropertyValue("--t-" + role.floor)) || own;
      const sizes = [own].concat(LEAD_TOKENS.map((k) => parseFloat(cs.getPropertyValue("--t-" + k)))
        .filter((v) => v < own && v >= floor).sort((a, b) => b - a));
      n.dataset.ladder = sizes.join(" ");                               // for growLeads()
      let ok = wholeLead(n);
      for (let i = 1; !ok && i < sizes.length; i++) { n.style.fontSize = Math.max(18, sizes[i]) + "px"; ok = wholeLead(n); }
      for (let k = built + 1; !ok && k <= role.max(built); k++) { n.dataset.lines = String(k); ok = wholeLead(n); }
      if (!ok) n.dataset.cutText = "";
    }
  }
  /* The grow-back (plan T390 §5, "With the height pass"; TY-R4), called once at the end of fit()'s
     height pass, only when something was dropped: a drop never narrows a lead's line but can nearly
     double it (`.act__main`, `.duo` and `.travel__body` become one column when their second child is
     dropped), so a lead fitText() stepped down for a half-width pane may now fit larger. Each drawn
     lead under its stylesheet size tries the next larger step of its ladder (`data-ladder`) on its
     built lines; the step stays only when the lead is whole and the view does not overflow, else the
     size and lines it had are put back and the lead stops. No height pass follows, so nothing loops:
     at most a ladder's length of tries a lead. Then a lead still marked cut that is whole as it now
     stands loses the mark. The names' blocks (`.dest`, `.refhero`, `.now__top`) keep their columns
     on a drop, so in practice it moves the sentences. */
  function growLeads() {
    for (const n of ui.host.querySelectorAll(".lead")) {
      if (!n.offsetParent) continue;                                   // not drawn
      if (n.style.fontSize) {                                          // under its own size
        const sizes = (n.dataset.ladder || "").split(" ").map(Number), built = n.dataset.built || "1";
        let i = sizes.indexOf(parseFloat(n.style.fontSize));
        while (i > 0) {
          const was = n.dataset.lines;
          n.dataset.lines = built;
          if (i === 1) n.style.fontSize = ""; else n.style.fontSize = Math.max(18, sizes[i - 1]) + "px";
          if (wholeLead(n) && !overflows()) { i--; continue; }
          n.style.fontSize = Math.max(18, sizes[i]) + "px"; n.dataset.lines = was;
          break;
        }
      }
      if (n.dataset.cutText !== undefined && wholeLead(n)) delete n.dataset.cutText;
    }
  }
  /* Whether a lead is drawn whole, the one measure (plan T390 §5): on one line, the painted width of
     its text (a Range over its contents, which an ellipsis does not shorten) against its own box;
     under a clamp, less than half a line hidden. Both boxes are divided by the drawn scale, as every
     box measured on the screen is here; the comparison is the same in any scale. */
  function wholeLead(n) {
    if (n.dataset.lines === "1") {
      const k = drawnScale(), r = document.createRange();
      r.selectNodeContents(n);
      return r.getBoundingClientRect().width / k <= n.getBoundingClientRect().width / k;
    }
    const cs = getComputedStyle(n), lh = parseFloat(cs.lineHeight) || parseFloat(cs.fontSize) * 1.2;
    return n.scrollHeight - n.clientHeight < lh / 2;
  }
  /* Nothing as large as the current objective (DECISIONS PG-15; stage CB2 part A),
     on Combat: after the text fit,
     and again after the leads grow back, a tally figure, the tally's ship name, the contract's title
     and the big line of Health or Your ship that is as large as the objective drops to the largest
     type token below the objective's size (read on the objective, so a region's tokens apply), never
     under 18 px. With no objective drawn nothing is capped. A capped text carries `data-capped`. */
  const CAP_BELOW = ".fig__num, .fig__name, .contract__title, .ref__big";
  function uncap() {
    for (const n of ui.host.querySelectorAll("[data-capped]")) { n.style.fontSize = ""; delete n.dataset.capped; }
  }
  function capBelow() {
    if (host.name !== "combat") return;
    const obj = ui.host.querySelector(".obj--now .obj__t");
    if (!obj || !obj.offsetParent) return;
    const cs = getComputedStyle(obj), size = parseFloat(cs.fontSize);
    const toks = LEAD_TOKENS.map((k) => parseFloat(cs.getPropertyValue("--t-" + k))).filter((v) => v < size);
    const below = Math.max(18, toks.length ? Math.max(...toks) : 18);
    for (const n of ui.host.querySelectorAll(CAP_BELOW)) {
      if (!n.offsetParent || parseFloat(getComputedStyle(n).fontSize) < size) continue;
      n.style.fontSize = Math.max(18, below) + "px";
      n.dataset.capped = "";
    }
  }
  /* A block of the view the fit left with nothing to draw (T524): every element in it dropped
     (`is-cut`) or itself left with nothing, and no text of its own. It takes no room (`is-hollow`),
     so the gap before it and the height it grew to count as room for the units that gave way: in
     Mining, portrait, band on, with the controls hidden, the row of panes with its one pane (Refine)
     dropped still stood 21 px tall after a 16 px gap. */
  function emptied(n) {
    if (n.classList.contains("is-cut")) return true;
    if (!n.children.length) return false;
    for (const x of n.childNodes) if (x.nodeType === 3 && x.textContent.trim()) return false;
    for (const k of n.children) if (!emptied(k)) return false;
    return true;
  }
  function hollow(b) {
    if (!b || b.parentNode !== ui.host) return;
    let on = b.children.length > 0;
    for (const x of b.childNodes) if (on && x.nodeType === 3 && x.textContent.trim()) on = false;
    for (const k of b.children) if (on && !emptied(k)) on = false;
    b.classList.toggle("is-hollow", on);
  }
  function overflows() {
    const v = ui.view;
    return v.scrollHeight > v.clientHeight + 1 || v.scrollWidth > v.clientWidth + 1;
  }
  let fitQueued = false;
  function queueFit() {                // a fit at the next frame, once however often it is asked for
    if (fitQueued) return;
    fitQueued = true;
    requestAnimationFrame(() => { fitQueued = false; fit(); });
  }
  // the border box: the padding the snug pass gives (fit()) is the fit's own, not a change of the region
  if (window.ResizeObserver) new ResizeObserver(queueFit).observe(ui.view, { box: "border-box" });

  // ---------------------------------------------------------------- shared pieces

  /* The head of an activity view: its name, where, and the next timer on the right (one the
     view does not already show: `shown` holds those timers' ids). */
  function headBlock(name, where, b, shown, tools) {
    const tm = nextTimer(b, shown);
    const named = tools === "contracts" || tools === "goods" || tools === "blueprints";
    return B("head", "act__head", { name: name, where: where, tm: tm, tools: named ? tools : !!tools }, (d, live) => {
      const n = h("header", "",
                  h("h1", "act__kind", icon(VIEW_ICON[d.name] || "dot"), VIEW_LABEL[d.name] || d.name),
                  d.where ? t("p", "act__where", d.where) : null);
      if (d.tm) n.appendChild(timerChip(d.tm, live));
      // stage P4b: Mining's way to the ore table, only with a `picks` block; stage CB2 part B2:
      // Combat's quiet way to the contract table in the same place, opening on the view filter Combat;
      // stage CG2 part B2: Cargo's quiet way to the goods table
      if (d.tools === "contracts") {
        n.appendChild(h("div", "act__tools", pkButton("pbtn--sm pbtn--quiet", "find", "Contract table", (e) => { if (e.detail < 2) ctOpenTable("combat"); })));
      } else if (d.tools === "goods") {
        n.appendChild(h("div", "act__tools", pkButton("pbtn--sm pbtn--quiet", "find", "Goods table", gtFromView)));
      } else if (d.tools === "blueprints") {   // stage AC3 part V: Crafting's quiet way to the blueprint table, as a layer
        n.appendChild(h("div", "act__tools", pkButton("pbtn--sm pbtn--quiet", "find", "Blueprint table", (e) => { if (e.detail < 2) btOpenTable(); })));
      } else if (d.tools) n.appendChild(h("div", "act__tools", pkButton("pbtn--sm", "find", "Ores", (e) => { if (e.detail < 2) pkOpenTable(); })));
      return n;
    });
  }

  /* The first timer to show beside a view's head: the soonest running, else the first ready. */
  function nextTimer(b, shown) {
    const ts = ((b && b.timers) || []).filter((x) => !shown || !shown.has(x.id));
    return ts.find((x) => x.state === "running") || ts.find((x) => x.state === "ready") || null;
  }

  function timerChip(tm, live) {
    const fig = h("b", "chip__fig num");
    const chip = h("p", "chip" + (tm.state === "ready" ? " chip--ok" : ""), icon(tm.kind === "refinery" ? "flask" : "clock"),
                   t("span", "chip__k", tm.label + (tm.where_short ? " · " + tm.where_short : "")), fig);
    if (tm.state === "running" && num(tm.ready_ms)) {
      live.push((now) => setText(fig, hms(tm.ready_ms - now)));
    } else {
      fig.textContent = "Ready";
    }
    chip.__chip = true;                // its level is set at each fit, by handsBeforeFit (CHIP_AT, or HANDS_BAND.chip);
                                       // a property, not an attribute: with no hands block the page is as before P2 (T807)
    return cut(chip, CHIP_AT);
  }

  /* A timer's figure: a countdown while running, its words after. */
  function timerFig(tm, cls, live) {
    const n = h("b", cls + " num");
    if (tm.state === "running" && num(tm.ready_ms)) live.push((now) => setText(n, hms(tm.ready_ms - now)));
    else n.textContent = tm.state === "done" ? "Done" : "Ready";
    return n;
  }
  function timerMeter(tm, live) {
    if (tm.state !== "running" || !num(tm.started_ms) || !num(tm.ready_ms) || tm.ready_ms <= tm.started_ms) return null;
    const m = meter(0, "meter--live");
    let last = -1;
    live.push((now) => {
      const f = Math.round(Math.max(0, Math.min(1, (now - tm.started_ms) / (tm.ready_ms - tm.started_ms))) * 200) / 200;
      if (f !== last) { last = f; m.style.setProperty("--v", String(f)); }
    });
    return m;
  }

  /* A list of timers, one line each: name and place, then the countdown or the timer's words. */
  function timerRows(list, live) {
    return h("ul", "trows", list.map((tm) => {
      const right = tm.state === "running" ? timerFig(tm, "trow__fig", live) : h("span", "trow__state", tm.state === "done" ? "Done" : "Ready");
      return h("li", "trow trow--" + tm.state,
               icon(tm.state === "running" ? (tm.kind === "refinery" ? "flask" : "clock") : "ok"),
               h("span", "trow__name", t("b", "", tm.label), t("span", "trow__sub", tm.text + (tm.where_short ? " · " + tm.where_short : ""))),
               right);
    }));
  }

  /* Stage B5 of plan T1009 (design T1012, D3): the contract the game tracks (`tracked`, STATE.md "`now`"), which
     only 5.0's path sends. Now draws it in the place of the log's compact card, Combat and Cargo as a block of its
     own under the view's head. Every word is the model's but the captions and what a null stands for; the giver,
     the title and the objective are the game's own texts and go through t() and lead() alone (text and `title`,
     never markup: PG-4). Not sent (missing) or nothing tracked (null): the views are today's.
     What gives way: on Now the block as the log's card (3); on Combat and Cargo TRACKED_CUT, under every other
     level of the two views, so it is the last to go. */
  const TRACKED_CUT = 1.8;
  const CON_NEW_MS = 15000;                          // how long "New" stands beside an objective whose text changed
  const conNew = { seen: null, until: 0 };           // the revision and objective drawn last; when the tag goes (performance.now())
  /* Whether "New" stands beside the objective of the card being drawn: from a payload whose revision and
     objective both differ from the ones drawn last, for CON_NEW_MS, over the views (one memory for the page).
     Nothing tracked, and details not here yet (`wait`), forget what was drawn: what follows is a first draw. */
  function trackedNew(x) {
    if (!x || x.wait) { conNew.seen = null; conNew.until = 0; return false; }
    const was = conNew.seen, now = performance.now();
    if (was && x.objective && x.revision !== was.revision && x.objective !== was.objective) conNew.until = now + CON_NEW_MS;
    conNew.seen = { revision: x.revision, objective: x.objective };
    return now < conNew.until;
  }
  function trackedOf(m) {              // the view's tracked contract, or null: not sent, or nothing tracked
    if (m.tracked === null) trackedNew(null);
    return m.tracked && typeof m.tracked === "object" ? m.tracked : null;
  }
  function trackedPay(c) {             // a contract of the log's: its pay as the model words it, else the older `reward`
    const pay = c.payout && typeof c.payout === "object" ? trkStr(c.payout.pay) : null;
    return pay ? h("p", "contract__pay num", pay)
      : c.reward ? h("p", "contract__reward", h("b", "num", c.reward), h("span", "", "aUEC")) : null;
  }
  function conStaleKey() {             // the band's words and mark for a stream that has stopped
    return h("p", "stale-key", icon("warn"), "No new readings");
  }
  /* `log`: on Now the block's data, whose `contract` gives the pay (only for the same contract) and which draws
     `also`; null on Combat and Cargo, where the view's own card stands under this one. */
  function trackedCard(x, log, live) {
    const objective = x.wait ? "?" : trkStr(x.objective);
    const obj = h("li", "obj obj--now", h("span", "obj__n", "•"),
                  lead("span", "obj__t" + (x.wait || !objective ? " obj__none" : ""), objective || "No objective shown in the game", "sentence", 3));
    if (trackedNew(x) && objective) {
      const tag = h("span", "obj__new", "New");
      obj.appendChild(tag);
      live.push(() => { if (tag.parentNode && performance.now() >= conNew.until) { tag.remove(); queueFit(); } });
    }
    const done = x.wait ? "?" : trkStr(x.progress);
    const left = x.wait ? null : x.out === true ? h("span", "contract__left contract__left--out", icon("stop"), "Time is up")
      : trkStr(x.left) ? h("span", "contract__left", x.left) : null;
    return h("article", "contract contract--compact contract--tracked" + (x.stale ? " is-stale" : ""),
             h("header", "contract__head",
               h("p", "contract__giver", h("span", "contract__from", "From"), t("b", "", x.wait ? "?" : trkStr(x.giver) || "No giver")),
               h("span", "contract__tag", "Tracked in game"),
               log && log.contract && x.same === true && !x.wait ? trackedPay(log.contract) : null),
             t("h2", "contract__title", x.wait ? "?" : trkStr(x.title) || "?", 2),
             h("ol", "objs", obj),
             done || left ? h("p", "contract__count", done ? h("span", "contract__done", done) : null, left) : null,
             log && trkStr(x.also) ? t("p", "contract__also", x.also, 1) : null,
             x.stale ? conStaleKey() : null);
  }
  function trackedBlock(m) {           // Combat's and Cargo's block, or null
    const x = trackedOf(m);
    return x ? B("tracked", "con-tracked", x, (d, live) => cut(trackedCard(d, null, live), TRACKED_CUT)) : null;
  }

  /* The contract, as every view draws it. `kind`: "compact" (only the current objective),
     "normal" or "full" (Mission: the current one larger). `stops` replaces the objectives with
     a checklist of a haul's stops (Cargo). */
  /* Stage TR2: a block with the tracker's keys gains its first line (`line`, a button
     that picks the Contracts view by hand; absent with one contract), the pay as the model words it
     (`payout.pay`, its own "aUEC" and "est." in it) in the reward's place, `time.text` and the
     estimate's source once (`est_from`, after the fixed caption "est.:") in the count line, and the
     brief's seven parts on one line, which gives way at `briefAt` (2.5, Now's compact block 3.2).
     `payout.rep`, `blueprints` and `partial` are the tracker's. A block with none of these keys (a
     service from before the tracker) draws exactly as before. */
  function contractCard(c, kind, stops, briefAt, noSite) {   // noSite: Combat's, whose band or records pane says the site
    const head = h("header", "contract__head",
                   h("p", "contract__giver", h("span", "contract__from", "From"), t("b", "", c.giver || "Unknown giver")),
                   c.kind_name ? t("span", "contract__kind", c.kind_name) : null,
                   trackedPay(c));
    let line = null;
    if (trkStr(c.line)) {
      line = h("button", "contract__line", icon("flag"), c.line);
      line.type = "button";
      line.title = "Open Contracts";
      line.addEventListener("click", (e) => change("/api/view", { view: "contracts" }, line, "The view", null, e));
    }
    const card = h("article", "contract contract--" + kind, line, head, t("h2", "contract__title", c.title, 2));
    if (stops && stops.length) {
      card.appendChild(stopList(stops));
    } else {
      const objs = c.objectives || [];
      const ol = h("ol", "objs");
      // the rows the service left out above and below, and the ones the fit drops (writeMore)
      if (kind !== "compact") ol.appendChild(moreLine("li", "obj obj--cut", "above", c.before));
      const nowAt = objs.findIndex((o) => o.state === "now");
      objs.forEach((o, i) => {
        if (kind === "compact" && o.state !== "now") return;
        const st = o.state === "now" ? "now" : o.state === "done" ? "done" : o.state === "failed" ? "failed" : o.state === "next" ? "next" : "later";
        const word = st === "now" && c.lead ? c.lead : null, stop = !!word && word.stop;       // a guild job's (gjPut)
        const li = h("li", "obj obj--" + st + (stop ? " obj--stop" : ""),
                     h("span", "obj__n", st === "done" ? icon("check") : st === "failed" ? icon("x") : stop ? icon("stop") : two(c.before + i + 1)),
                     st === "now" ? lead("span", "obj__t", stop ? word.say : o.text, "sentence", 3) : t("span", "obj__t", o.text, 2),
                     o.optional ? h("span", "obj__opt", "optional") : null,
                     word ? h("span", "obj__why", word.why) : null, stop ? h("span", "obj__was", o.text) : null);
        // Those after the current one go first, the last first; then those above it, the first first, so
        // that "N more above" counts a run at the top of the list, not a gap beside the current one (T142).
        // All at 2, the value of the pane they may sit in (Salvage's and Cargo's `act__main`), so they go
        // before it: below it, the pane went first, the current objective with it (T149, review T147 F1).
        // The order inside the list is the rows' `data-drop`, read after `data-cut`.
        const below = objs.length - 1 - nowAt;                    // rows after the current one (all, without one)
        if (st !== "now" && kind !== "compact") countRow(li, 2, "", nowAt >= 0 && i < nowAt ? below + i : objs.length - 1 - i);
        ol.appendChild(li);
      });
      if (kind === "compact" && !objs.some((o) => o.state === "now") && c.current) {
        ol.appendChild(h("li", "obj obj--now", h("span", "obj__n", "•"), lead("span", "obj__t", c.current, "sentence", 3)));
      }
      if (kind !== "compact") ol.appendChild(moreLine("li", "obj obj--cut", "below", c.after));
      card.appendChild(ol);
    }
    const time = c.time && typeof c.time === "object" ? trkStr(c.time.text) : null;
    const done = c.progress && typeof c.progress === "object" ? trkStr(c.progress.text) : null;   // "4 of 5 done" (T456)
    const src = trkStr(c.est_from);
    if (c.count || c.status !== "active" || time || src || done) {
      card.appendChild(h("p", "contract__count", c.count || "",
                         done ? h("span", "contract__done", done) : null,
                         time ? h("span", "", time) : null,
                         c.status && c.status !== "active" ? h("span", "contract__status contract__status--" + c.status, c.status) : null,
                         src ? h("span", "contract__src", "est.: " + src) : null));
    }
    const brief = trkBrief("p", "contract__brief clamp1", c.brief, false, !noSite);
    if (brief) card.appendChild(cut(brief, briefAt || 2.5));
    return card;
  }

  function stopList(stops) {
    return h("ol", "stops", stops.map((s, i) => {
      const st = s.state === "done" ? "done" : s.state === "active" ? "now" : "later";
      const amount = num(s.scu) ? (num(s.delivered) && s.kind === "dropoff" ? s.delivered + "/" + s.scu : String(s.scu)) : null;
      return h("li", "stop stop--" + st,
               h("span", "obj__n", st === "done" ? icon("check") : two(i + 1)),
               h("span", "stop__kind", s.kind === "pickup" ? "Pick up" : "Drop off"),
               h("span", "stop__what", t("b", "stop__place", s.place || "A stop"), s.item ? t("span", "stop__item", s.item) : null),
               amount ? h("span", "stop__scu num", amount, h("small", "", " SCU")) : null);   // `verified` not drawn (T221)
    }));
  }

  /* A key press (plan T781 §4.11 surface 1, KY-V1 to KY-V4; shared with the hands block and the rig
     reference): one input of the payload, `{dev, parts, tag, changed, was, shared}` or a cleared slot
     `{dev, cleared, was}`. The icon of its `dev` (never worked out of the words), one cap per word of
     `parts` joined by "+", then the tag when there is one, boxed when `shared`. `changed`: the caps
     filled, then "was" and each replaced binding in dashed caps. `cleared`: the icon, the replaced
     bindings in dashed caps, "removed"; with nothing replaced nothing. Anything else draws nothing. */
  function keyWords(xs) {              // one binding's words: a list of one or more strings, at most KEYS_MAX.words
    if (!Array.isArray(xs) || !xs.length || !xs.every((w) => typeof w === "string" && w)) return null;
    return xs.slice(0, KEYS_MAX.words);
  }
  function keyCaps(words, old) {
    const out = [];
    words.forEach((w, i) => { if (i) out.push(h("span", "kp__plus", "+")); out.push(h("span", old ? "kc kc--old" : "kc", w)); });
    return old ? h("span", "kp__old", out) : out;
  }
  function keyPress(x) {
    if (!x || typeof x !== "object" || KEY_DEVS.indexOf(x.dev) < 0) return null;
    const was = (Array.isArray(x.was) ? x.was.slice(0, KEYS_MAX.was) : []).map(keyWords).filter(Boolean);
    if (x.cleared === true) {
      return was.length ? h("span", "kp kp--cleared", icon(x.dev, "kp__dev"),
                            h("span", "kp__was", was.map((w) => keyCaps(w, true)), "removed")) : null;
    }
    const words = keyWords(x.parts);
    if (!words) return null;
    const tag = typeof x.tag === "string" ? x.tag : "";
    const changed = x.changed === true;
    return h("span", "kp" + (changed ? " kp--yours" : ""), icon(x.dev, "kp__dev"), keyCaps(words, false),
             tag ? h("span", "kp__tag" + (x.shared === true ? " kp__tag--shared" : ""), tag) : null,
             changed && was.length ? h("span", "kp__was", "was", was.map((w) => keyCaps(w, true))) : null);
  }
  /* An action's inputs as presses, controller, keyboard, mouse, each device's in the payload's order
     (KY-V2), then the first KEYS_MAX.inputs of them: ordered first, so a controller press late in the
     payload is drawn and a keyboard one goes (review T803 F4). Each press in a guard of its own; the
     first KEYS_SCAN inputs looked at. */
  function keyPresses(inputs) {
    if (!Array.isArray(inputs)) return [];
    const xs = inputs.slice(0, KEYS_SCAN), out = [];
    for (const d of KEY_DEVS) {
      for (const x of xs) {
        if (out.length >= KEYS_MAX.inputs) return out;
        if (!x || x.dev !== d) continue;
        const p = guarded("key press", () => keyPress(x));
        if (p) out.push(p);
      }
    }
    return out;
  }
  function keyLine(inputs) {           // a group of presses as one key line (a list row; the hands block's)
    const ps = keyPresses(inputs);
    return ps.length ? h("span", "kl", h("span", "kg", ps)) : null;
  }
  /* A strip row's key line (surface 2, KY-V6): one group per action that has a press, in the payload's
     order, labeled with the action's label when its part has more than one action, else with the
     part's job when the item has more than one part, else not at all. None: null, and the row is
     today's. */
  function rowKeys(x) {
    if (!x || !Array.isArray(x.parts)) return null;
    const parts = x.parts.slice(0, KEYS_MAX.parts).filter((p) => p && typeof p === "object" && Array.isArray(p.actions));
    const groups = [];
    for (const p of parts) {
      const acts = p.actions.slice(0, KEYS_MAX.actions).filter((a) => a && typeof a === "object");
      for (const a of acts) {
        const ps = keyPresses(a.inputs);
        if (!ps.length) continue;
        const lbl = acts.length > 1 ? a.label : parts.length > 1 ? p.what : null;
        groups.push(h("span", "kg", typeof lbl === "string" && lbl ? h("span", "kg__lbl", lbl) : null, ps));
      }
    }
    return groups.length ? h("span", "kl", groups) : null;
  }
  /* The keyboard-only list under the strip's rows (surface 3, KY-V9): a box of its own "+N more" scope
     (the head keeps counting the strip's rows alone), a sub-head with the title and "+N more in the rig
     reference" (N: `total` less the rows drawn, plus the rows the fit drops), then a row per item with a
     press, the job at the left and the presses at the right, each a counted row at CTL_LIST_AT. The
     box has no level of its own: the stylesheet hides it with no drawn row and while the keys unit is
     dropped (KY-V10). Not the shape of §4.7, or no row: null. */
  function keysList(e) {
    if (!e || typeof e !== "object" || typeof e.title !== "string" || !e.title || !Array.isArray(e.items)) return null;
    if (typeof e.total !== "number" || !isFinite(e.total) || e.total < 0) return null;
    const rows = [];
    for (const x of e.items.slice(0, KEYS_MAX.list)) {
      const row = guarded("controls list row", () => {
        if (!x || typeof x !== "object" || typeof x.what !== "string" || !x.what) return null;
        const kl = keyLine(x.inputs);
        return kl ? countRow(h("div", "ctl__item ctl__item--x", h("dt", "", x.what), h("dd", "", kl)), CTL_LIST_AT) : null;
      });
      if (row) rows.push(row);
    }
    if (!rows.length) return null;
    const more = moreLine("span", "ctl__more", "below", Math.max(0, Math.min(Math.floor(e.total), KEYS_MORE_MAX) - rows.length));
    more.dataset.word = "in the rig reference";
    writeMoreOne(more);
    const box = h("div", "ctl__extra", h("h3", "ctl__sub cap", h("span", "", e.title), more), h("dl", "ctl__list", rows));
    box.dataset.moreScope = "";
    return box;
  }

  /* The controls strip: the handful of stick and throttle controls for this mode, each control's
     name and job whole (they wrap: T221, the README review saw a third job and two names cut in
     portrait). What they do, never whether they were checked in a ship: the rows' `status` is not
     drawn (T221, DECISIONS VW-10). With `keys` "ok" or "old" (stage P1) a row whose actions hold
     presses gains a key line under its job and the block the keyboard-only list under its rows; with
     `keys` "none", absent or unknown the block is the one drawn before (KY-V8). */
  function controlsBlock(c, prio, rowAt) {
    if (ctlWord === "hide") return null;   // page.controls (DX-P1): drawBlocks skips it, and fit() gives its room to the view
    return B("ctl", "ctl frame", c, (d) => {
      const keyed = d.keys === "ok" || d.keys === "old";
      const lines = d.items.map((x) => (keyed ? guarded("controls keys", () => rowKeys(x)) || null : null));
      const anyKeys = lines.some(Boolean);
      const extra = keyed ? guarded("controls list", () => keysList(d.extra)) || null : null;
      const n = h("div", "",
                  h("h2", "ctl__title cap", icon("stick"), h("span", "", d.title),
                    moreLine("span", "ctl__more", "below", 0),       // how many controls the fit dropped, in the head: no line of its own
                    d.keys === "old" && (anyKeys || extra) ? h("span", "ctl__old", "keys may be out of date") : null,
                    anyKeys ? h("span", "ctl__nokeys", "keys in the rig reference") : null),   // shown while the keys unit is dropped
                  h("dl", "ctl__list", d.items.map((x, i) => {
                    const item = h("div", "ctl__item", h("dt", "", x.where || ""), h("dd", "", x.what || ""), lines[i]);
                    // past the first CTL_KEEP, a control is the first thing a crowded view drops (7, after
                    // the type steps), or at `rowAt` where the view sets one (Mining: DECISIONS PG-13, Dec 8);
                    // in a keyed block at CTL_KEYED_ROWS_AT, before its keys (stage P1)
                    return i >= CTL_KEEP ? countRow(item, rowAt || (anyKeys ? CTL_KEYED_ROWS_AT : CTL_ROWS_AT)) : item;
                  })),
                  extra,
                  anyKeys ? cut(h("i", "ctl__keysunit"), CTL_KEYS_AT) : null);   // every key line, as one unit of the fit
      n.dataset.moreScope = "";
      // the text steps down first (the fit writes data-step="N"; the stylesheet re-scopes the type tokens)
      n.dataset.shrink = String(CTL_SHRINK);
      n.dataset.steps = CTL_STEPS;
      return cut(n, prio || 3);
    });
  }

  /* The hands block (plan T781 §4.11 surface 4, stage P2, KY-V16 to KY-V22): the message's top-level
     `hands`, read into a clean copy by handsData (a shape not §4.7's draws no block: null), then drawn
     by handsBlock. `since_s` is left out of the copy, so a message that changes only it rebuilds
     nothing (drawBlocks compares the copy's JSON). */
  function handsText(x) { return typeof x === "string" && x ? x : null; }
  function handsData(H) {
    if (!H || typeof H !== "object" || Array.isArray(H) || HANDS_CONTEXTS.indexOf(H.context) < 0) return null;
    const title = handsText(H.title);
    if (!title) return null;
    const name = H.name == null ? null : handsText(H.name);
    const head = H.head == null ? null : handsText(H.head);
    if ((H.name != null && !name) || (H.head != null && !head)) return null;
    const keys = H.keys === "ok" || H.keys === "old" ? H.keys : "none";   // an unknown word: "?", never a guess
    const groups = [];
    let rows = 0;
    if (keys !== "none" && Array.isArray(H.groups)) {
      for (const g of H.groups) {
        if (groups.length >= HANDS_MAX.groups || rows >= HANDS_MAX.rows) break;
        if (!g || typeof g !== "object" || !handsText(g.title) || !Array.isArray(g.items)) continue;
        const items = [];
        for (const x of g.items) {
          if (rows + items.length >= HANDS_MAX.rows) break;
          if (!x || typeof x !== "object" || !handsText(x.what) || !Array.isArray(x.inputs)) continue;
          items.push({ what: x.what, inputs: x.inputs.slice(0, KEYS_SCAN) });   // keyPresses orders, then cuts (T803 F4)
        }
        if (!items.length) continue;
        rows += items.length;
        groups.push({ title: g.title, items: items });
      }
    }
    // N of "+N more" counts the list's items not drawn: `total`, at most KEYS_MORE_MAX as keysList's (an
    // absurd total prints a plain figure), less the rows drawn (a total that is not a count adds nothing),
    // plus the rows the fit drops (writeMoreOne)
    const total = typeof H.total === "number" && isFinite(H.total) && H.total >= 0 ? Math.min(Math.floor(H.total), KEYS_MORE_MAX) : 0;
    return { context: H.context, title: title, name: name, head: name ? head : null, keys: keys, total: total, groups: groups };
  }
  /* `lv`: {block, rows, later, shrink, band}: the block's level, the first group's rows past CTL_KEEP,
     the rows of a later group, the type steps' level, and whether it is in HANDS_BAND (the view's foot). */
  function handsBlock(d, lv) {
    return B("hands", "ctl hands frame", { d: d, lv: lv }, (x) => {
      const { d, lv } = x;
      const groups = [];
      let k = 0, drawn = 0;
      d.groups.forEach((g, gi) => {
        const rows = [];
        for (const it of g.items) {
          const row = guarded("hands row", () => {
            const kl = keyLine(it.inputs);
            return kl ? h("div", "ctl__item ctl__item--x", h("dt", "", it.what), h("dd", "", kl)) : null;
          });
          if (!row) continue;
          // the first group's first CTL_KEEP rows go with the block; the others are counted rows
          if (gi > 0) countRow(row, lv.later);
          else if (k >= CTL_KEEP) countRow(row, lv.rows);
          if (lv.band && row.dataset.cut !== undefined) row.dataset.at = row.dataset.cut;   // handsBeforeFit lifts it
          if (gi === 0) k += 1;
          rows.push(row);
        }
        drawn += rows.length;
        if (rows.length) groups.push(h("div", "hands__g", h("h3", "ctl__sub cap", h("span", "", g.title)), h("dl", "ctl__list", rows)));
      });
      const more = moreLine("span", "ctl__more", "below", Math.max(0, d.total - drawn));
      more.dataset.word = "in the rig reference";
      writeMoreOne(more);
      const n = h("div", "",
                  h("h2", "ctl__title cap", icon("pad"), h("span", "", d.title), more,
                    d.keys === "old" ? h("span", "ctl__old", "keys may be out of date") : null),
                  d.name ? h("p", "hands__name", h("span", "", d.name), d.head ? h("span", "hands__head", d.head) : null) : null,
                  groups.length ? groups : h("p", "hands__q", "?"));
      n.dataset.moreScope = "";
      n.dataset.shrink = String(lv.shrink);
      n.dataset.steps = CTL_STEPS;
      if (lv.band) { n.dataset.band = ""; n.dataset.at = String(lv.block); n.dataset.atShrink = String(lv.shrink); }
      return cut(n, lv.block);
    });
  }
  /* The block for a view, or null (KY-V16): only with page.controls "show", a context of the three and
     a sound shape (the message's top-level `hands`, from `payload`); `prio` and `rowAt` are the strip's levels where the view calls it in the strip's
     place, none for the view's foot (HANDS_BAND). */
  function handsHere(prio, rowAt) {
    if (ctlWord !== "show" || !payload || typeof payload !== "object") return null;
    const d = guarded("hands", () => handsData(payload.hands));   // the message's top level, beside `board`
    if (!d) return null;
    const lv = prio === undefined
      ? { block: HANDS_BAND.block, rows: HANDS_BAND.rows, later: HANDS_BAND.later, shrink: HANDS_BAND.steps, band: true }
      : { block: prio, rows: rowAt || CTL_ROWS_AT, later: HANDS_LATER_AT, shrink: CTL_SHRINK, band: false };
    return handsBlock(d, lv);
  }
  /* The held height (KY-V21; plan §4.11 "The held height"): after every fit that leaves a hands block
     drawn, its height is kept with the view's name, the view region's size, page.controls and the other
     blocks' data (drawBlocks' JSON of each); before every fit, while all of those are the same, the
     block gets that height as a plain min-height, so the fit meets the heights it met before and drawing
     or stowing a tool moves nothing. Anything else clears it and forgets the hold. The head's timer
     chips get their level here too, at every fit, both ways (KY-V20). */
  let handsHold = null;                // {sig, px}
  function handsNode() {
    const blk = host.blocks.get("hands");
    return blk && blk.node.parentNode === ui.host ? blk.node : null;
  }
  function handsSig() {
    const parts = [host.name, ui.view.offsetWidth, ui.view.offsetHeight, ctlWord];
    for (const [k, blk] of host.blocks) if (k !== "hands" && !isFree(k)) parts.push(k + "\u0001" + blk.json);
    return parts.join("\u0002");
  }
  function handsBeforeFit() {
    const node = handsNode();
    const band = !!node && node.dataset.band !== undefined;
    // HANDS_BAND sits above every level a view has, but a few lists level their rows by their place
    // (Selling's sell rows at 3 + i): while one of the view's own units stands at or above the band, the
    // whole band, the chip included, is lifted over it by the same step, its order kept
    let lift = 0;
    if (band) {
      let top = -Infinity;
      for (const n of ui.host.querySelectorAll("[data-cut]")) {
        if (!n.__chip && !n.__late && !node.contains(n)) top = Math.max(top, +n.dataset.cut || 0);
      }
      if (top >= HANDS_BAND.block) lift = (Math.floor(Math.round((top - HANDS_BAND.block) * 100) / 10) + 1) / 10;   // the next tenth above it
      const at = (x) => String(Math.round((x + lift) * 100) / 100);
      for (const n of [node].concat(Array.from(node.querySelectorAll("[data-at]")))) n.dataset.cut = at(+n.dataset.at);
      node.dataset.shrink = at(+node.dataset.atShrink);
    }
    for (const c of ui.host.querySelectorAll("[data-cut]")) {
      if (!c.__chip) continue;
      c.dataset.cut = String(band ? Math.round((HANDS_BAND.chip + lift) * 100) / 100 : CHIP_AT);
    }
    if (!node) { handsHold = null; return null; }
    const sig = handsSig();
    if (handsHold && handsHold.sig === sig) node.style.minHeight = handsHold.px + "px";
    else { node.style.minHeight = ""; handsHold = null; }
    return sig;
  }
  function handsAfterFit(sig) {
    const node = handsNode();
    if (!node || sig === null || node.classList.contains("is-cut")) {
      if (node) node.style.minHeight = "";
      handsHold = null;
      return;
    }
    // as min-height reads it (border-box, unscaled), back on the layout's 1/64 px grid: the computed style gives
    // three decimals, and 187.734px held a 187.734375 px block at 187.71875 (T807)
    const px = parseFloat(getComputedStyle(node).height);
    handsHold = { sig: sig, px: px > 0 ? Math.round(px * HANDS_GRID) / HANDS_GRID : node.offsetHeight };
  }

  /* The law pane is drawn when `law` has a jurisdiction, a mark or (Combat, stage CB2 part A) a crime:
     a crime with neither stands in the pane alone (the lead's ruling on review T489, fix round T499). */
  function lawShown(law) {
    return !!law && !!(law.jurisdiction || (law.marks || []).length || crimeLine(law.crime));
  }
  function lawPane(law) {
    if (!lawShown(law)) return null;
    return h("div", "ref law", cap("Law here"),
             law.jurisdiction ? t("p", "law__j", law.jurisdiction) : null,
             h("ul", "marks", (law.marks || []).map((mk) => h("li", "mark" + (mk.on ? " mark--on" : " mark--off"), icon(mk.icon === "noshield" ? "noshield" : "eye"), t("span", "", mk.text)))),
             crimeLine(law.crime));
  }
  /* Combat's law pane (stage CB2 part A, ruling U90): the newest of the user's own crimes, its name,
     "Felony" or "Misdemeanor" and its time, each the model's words; none with `crime` null (and on
     every other view, whose `law` has no `crime`). */
  function crimeLine(c) {
    if (!c || typeof c !== "object" || typeof c.name !== "string" || !c.name) return null;
    const str = (x) => (typeof x === "string" && x ? x : null);
    return h("p", "law__crime", h("span", "cap", "Crime"), t("b", "", c.name),
             str(c.text) ? h("span", "", c.text) : null, str(c.when) ? h("span", "fdate", c.when) : null);
  }

  function needRows(items) {
    return h("div", "needs", items.map((x) => h("div", "need" + (x.ok ? " need--ok" : ""),
      t("span", "need__name", x.name),
      h("b", "num", x.held || "–"),
      h("span", "need__of", "of " + (x.need || "?") + " " + (x.unit || "")),
      meter(x.fill, x.ok ? "meter--ok" : ""),
      x.note ? h("span", "need__note", x.ok ? icon("check") : null, x.note) : null)));
  }

  function fig(capText, big, unit, sub, extra) {
    return h("div", "fig" + (extra && extra.cls ? " " + extra.cls : ""),
             h("h2", "cap", capText),
             h("p", "fig__line", h("b", "fig__num num", big), unit ? h("span", "fig__unit", unit) : null),
             extra && extra.meter !== undefined ? meter(extra.meter, extra.meterCls) : null,
             sub ? t("p", "fig__sub", sub, 2) : null,
             extra && extra.note ? h("p", "fig__note", extra.note) : null);
  }

  function frameOnly(name) {
    const label = VIEW_LABEL[name] || name;
    return [B("head", "act__head", { name: name }, (d) => h("header", "", h("h1", "act__kind", icon(VIEW_ICON[d.name] || "dot"), label))),
            B("empty", "empty", null, () => h("div", "", h("p", "empty__t", name === "daylight" ? "No clock for any planet" : "Nothing to show here yet"),
              h("p", "empty__sub", "This view's part of the dashboard could not be built just now.")))];
  }

  function emptyBlock(text, sub) {
    return B("empty", "empty", { text: text, sub: sub }, (d) => h("div", "", t("p", "empty__t", d.text, 2), d.sub ? t("p", "empty__sub", d.sub, 3) : null));
  }

  // ---------------------------------------------------------------- the small blocks (stage P5)
  /* With no plan, or where the plan gives no list, Now, Travel, Refinery, Selling, Salvage, Cargo
     and Idle draw what their models carry from the tables and the picks (plan T277 §4.5, stage P5).
     Every line, figure and date is the model's; the
     page adds only its fixed words ("better:", "best", "at", "about", "Sells best:") and the heads.
     Each new block goes before anything its view drew before (NP-R22): its `data-cut` is above the
     view's highest level today and under the controls' type steps (CTL_SHRINK, PG-14). */
  const HERE_MAX = 4;                  // Now's Here: at most four lines
  const SITE_ROWS = 9;                 // Now's block of the place the user is at
  const ARRIVE_MAX = 5;                // Travel's On arrival: at most five
  const BEST_MAX = 3;                  // Cargo's Sells best: at most three
  const strList = (a) => (Array.isArray(a) ? a.filter((x) => typeof x === "string" && x) : []);
  /* One line of a list. `parts` (the model's pieces of a line with several dated figures, which joined
     give the line) draws the line as its pieces, each unbreakable, in a box one line high that wraps
     and hides what wraps: a piece that does not fit whole is not shown at all, so a cut never takes a
     date; the whole line is the title. Without pieces the line is drawn as given. */
  function pieceLine(text, parts) {
    const ps = strList(parts);
    if (ps.length < 2 || ps.join("") !== text) return t("span", "", text, 1);
    const n = h("span", "pieces", ps.map((x) => h("span", "piece", x)));
    n.title = text;
    return n;
  }
  /* A line's icon, by what the line is about: a refinery line, a price line, else the rocks. Only a
     mark beside the model's words; the words are drawn as given. */
  function lineIcon(text) {
    return icon(/^Refinery\b/.test(text) ? "flask" : /^(Buys|Sells)\b/.test(text) ? "sell" : /^(No ship services|Refuel and repair|No refuel or repair)\b/.test(text) ? "ship" : "pick");
  }
  function hList(lines, parts, max, ic) {          // `ic`: one icon for every line (else by the line)
    const ps = Array.isArray(parts) ? parts : [];
    return h("ul", "hlist", lines.slice(0, max).map((x, i) => h("li", "", ic ? icon(ic) : lineIcon(x), pieceLine(x, ps[i]))));
  }
  /* A small block (`.hblk`): a head with its words on the right, then its lines. */
  function hBlock(head, asof, kids, cls) {
    return h("section", "hblk frame" + (cls ? " " + cls : ""),
             h("h2", "hblk__h", h("span", "cap", head), asof ? t("span", "asof", asof) : null), kids);
  }
  /* The injury line: the warn icon, "Health" and the model's words on up to two lines. Combat's `health` block is
     this line, and since stage AC3 part L Now's is too: one
     function, so the two never drift apart. */
  function healthLine(text) {
    return h("p", "", icon("warn"), h("span", "cap", "Health"), t("span", "", text, 2));
  }
  /* Now's picked blueprints (stage AC3 part L, ruling U125): the model's
     `crafts` (dashboard/STATE.md), its `lines` each one line of the "Picked" block's list (the icon `doc`, cut at its
     end, whole in the title), then "+N more" with the model's `more` alone, only above 0. The lines and their "+N
     more" are one kind (`data-group` "crafts") at 6.7, the first thing Now drops, and a gain from the tables
     (`data-fresh`): they come back only when nothing more important stays dropped, so wherever anything of Now gave
     way the craft lines are among it (Here's digest at 6.5 is tried back before them). Null: no line to draw. */
  function nowCrafts(x) {
    if (!x || typeof x !== "object") return null;
    const lines = strList(x.lines);
    return lines.length ? { lines: lines, more: num(x.more) && x.more >= 1 ? Math.floor(x.more) : 0 } : null;
  }
  function craftLines(c, kind) {        // `kind`: each line carries the kind (else the block it is alone in does)
    const lis = c.lines.map((x) => h("li", "hlist__craft", icon("doc"), t("span", "", x, 1)));
    if (c.more) lis.push(h("li", "hlist__more", h("span", "more", "+" + c.more + " more")));
    if (kind) for (const li of lis) craftKind(li);
    return lis;
  }
  function craftKind(node) {
    node.dataset.group = "crafts";
    return fresh(node, 6.7);
  }
  /* A dated figure and then its place, on one line: the figure and its date never shrink, the place
     after them is what an ellipsis shortens; the whole
     line is the title. `keep`: the texts and nodes before the place, spaces included; `at`: the place
     or null (then nothing is shortened). */
  function datedLine(tag, cls, keep, at) {
    const n = h(tag, "dl" + (cls ? " " + cls : ""), h("span", "dl__keep", keep), at ? h("span", "dl__at", " at " + at) : null);
    n.title = n.textContent.replace(/\s+/g, " ").trim();
    return n;
  }
  const fdate = (date) => (date ? h("span", "fdate", "(" + date + ")") : null);
  /* A Refinery row from the tables: the ore; its bonus here with its date (none at all with no report
     here: no "+0%", no words); then the better station, "better: " (or, with no bonus here, "best: ")
     with the station and its bonus in bold and the date after, where only the station's name shortens.
     `place` (the best bonuses here, no picks): no "better" line at all, whatever the row carries (T435
     ruling 1b: the chosen design draws none there). */
  function refPickRow(x, place) {
    const bt = !place && x.better && typeof x.better === "object" && pkStr(x.better.bonus) ? x.better : null;
    const here = pkStr(x.bonus);
    let better = null;
    if (bt) {
      const k = here ? "better:" : "best:";
      // the spaces between the parts are text for the title and a reader; the flex gap draws them
      better = h("p", "prow__better", h("span", "pb__k", k), " ",
                 h("b", "pb__b", pkStr(bt.at) ? [t("span", "pb__at", bt.at, 1), " "] : null, h("span", "pb__fig", bt.bonus)),
                 pkStr(bt.date) ? [" ", fdate(bt.date)] : null);
      better.title = [k, pkStr(bt.at), bt.bonus, pkStr(bt.date) ? "(" + bt.date + ")" : null].filter(Boolean).join(" ");
    }
    return h("div", "prow", t("span", "prow__k", x.ore, 1),
             here ? h("span", "prow__fig", h("b", "num " + (x.positive ? "pos" : "neg"), x.bonus), pkStr(x.date) ? [" ", fdate(x.date)] : null)
                  : h("span", "prow__fig"),
             better);
  }

  /* Cargo's lines under "Bought ...": up to three, the first starting "Sells best: ", each the price,
     its date, ", about " and the gain when the model has one, then " at " and the place, which alone
     shortens. Each goes before anything the view drew before (7.5, the last first). */
  function bestLines(best) {
    return h("ul", "hlist cargo__best", best.map((x, i) => fresh(h("li", "", icon("sell"),
      datedLine("span", "", [i ? null : "Sells best: ", h("span", "num", x.price), pkStr(x.date) ? [" ", fdate(x.date)] : null,
                             pkStr(x.gain) ? ", about " + x.gain : null], pkStr(x.at))), 7.5)));
  }

  // ---------------------------------------------------------------- the views

  /* 5.0's fields: where, and whose law (plan T1009 stage B7, design T1012 D5). `where` is Now's key for the place the
     game's own stream names: missing (the game's log alone) or null (no fresh reading, or no place in it) leaves the
     place cell as it was. `name`, `system` and `law.name` are texts the game sent, already cleaned and cut by the
     service: they are drawn as text nodes, whole in their titles. On foot this line is the only place the two marks
     show: the band is not drawn there. */
  const youAre = (name) => (/^Near /.test(name) ? "You are" : "You are at");      // T1081: "You are", "Near Baltz's Main Site"
  function whereBlock(w) {
    return h("div", "now__place", cap(youAre(w.name)), lead("p", "place__name", w.name, "name", 2),
             pkStr(w.system) ? h("p", "place__sub", t("span", "place__sys", w.system, 1)) : null, lawLine(pkObj(w.law)));
  }
  /* The law line: the key and the jurisdiction (neither without a name), the armistice lamp (only when lit), then the
     CrimeStat; nothing to say is no line. */
  function lawLine(law) {
    if (!law) return null;
    const name = pkStr(law.name), crime = pkObj(law.crime);
    const parts = [name ? h("span", "qt-state__k", "Law") : null, name ? t("span", "place__lawname", name, 1) : null,
                   law.armistice === true ? h("span", "lamp", "Armistice") : null, crime && pkStr(crime.text) ? placeCs(crime) : null].filter(Boolean);
    return parts.length ? h("p", "place__law", parts) : null;
  }
  function placeCs(crime) {            // the model's words in the model's tone: amber with the triangle, red with the octagon
    const bad = crime.tone === "bad";
    return h("span", "cs cs--" + (bad ? "bad" : "warn"), icon(bad ? "stop" : "warn"), crime.text);
  }

  /* Now (stage P5 adds): with no plan the view leads with the place: the game's own (`where`, stage B7:
     "You are at", its system, the law line), which wins over the log's ("You are
     at"); with neither, while the message has a `picks` block, the effective place under "Place" with its system
     and its source's words, or "Place not known" and a way to pick one (T435 ruling P1). With no place from
     the log the picks block's place keeps its block whatever `where` says. Then the contract and the timers as
     built, then Here (the model's digest `here`, told from the plan's `here` by its `lines` list) and
     Picked (`picked`) side by side where the region allows. Here gives way first (6.5), then Picked (6),
     both before anything the view drew before (5 and under). "No plan loaded" stays only for a service
     without `picks`. */
  function vNow(m, b) {
    const out = [];
    const timers = ((b && b.timers) || []).filter((x) => x.state !== "done" || x.source === "quick");
    const main = m.timer || null;
    const others = timers.filter((x) => !main || x.id !== main.id).slice(0, MAX_OTHER_TIMERS);
    const hasPlan = !!(m.next || (m.steps && m.steps.length));
    const picks = picksOf(b);
    const pl = picks ? pkObj(picks.place) : null;
    // T435 ruling P1: with a `picks` block and no place from the log, the lead is the effective place (its
    // name, then its system and its source's words) or "Place not known"; the block's data holds what it
    // reads from `picks.place`, so a new pick redraws it
    const pick = pl && pkStr(pl.spot) && pkStr(pl.name)
      ? { name: pkPlaceWords(pl).name, sub: [pkPlaceWords(pl).sub, pkStr(pl.system), PICK_SOURCE[pl.from] || null].filter(Boolean).join(" · ") } : null;
    // stage B7: the stream's place (5.0), the block's data so that a change redraws it; null without a name
    const game = pkObj(m.where) && pkStr(m.where.name) ? m.where : null;
    out.push(B("top", "now__top", { next: m.next, steps: m.steps || [], loc: m.location, where: b.strip && b.strip.where,
                                    timer: main, planned: hasPlan, picks: !!picks, pick: pick, game: game }, (d, live) => {
      const row = h("div", "");
      if (d.planned) {
        const left = h("div", "now__next", cap("Next step"), d.next ? lead("p", "next", d.next, "sentence", 3) : null);
        if (d.steps.length) {
          left.appendChild(h("ol", "steps", d.steps.map((s) => h("li", "step step--" + s.state,
            icon(s.state === "done" ? "check" : s.state === "now" ? "now" : "later"), t("span", "", s.text)))));
        }
        row.appendChild(left);
      } else if (!d.loc && d.picks && d.pick) {
        // no place from the log, a place the picks block gives (picked by hand, or the plan's): "Place", its
        // name, and under it its system and where it comes from, as given (T435 ruling P1)
        row.appendChild(h("div", "now__place", cap("Place"), lead("p", "place__name", d.pick.name, "name", 2),
                          d.pick.sub ? t("p", "place__sub", d.pick.sub, 1) : null));
      } else if (!d.loc && d.picks && !d.game) {
        // stage P5: no place the dashboard knows (nor the stream, stage B7), and a picker: the words and a way to pick
        // one (P4b's chooser)
        row.appendChild(h("div", "now__place", cap("Place"), lead("p", "place__name", PICK_NO_PLACE, "name", 2),
                          h("p", "place__sub", pkButton("pbtn--sm pbtn--quiet", "pin", "Pick a place",
                                                         (e) => { if (e.detail < 2) pkOpenPlaces("view"); }))));
      } else if (d.game) {
        row.appendChild(whereBlock(d.game));             // the stream's place wins over the log's while it is fresh
      } else {
        const where = d.loc ? (d.loc.name || d.loc.short) : (d.where && d.where.text);
        row.appendChild(h("div", "now__place", cap(d.loc ? youAre(where) : "Where"),
                          lead("p", "place__name", where || "Not known yet", "name", 2),
                          d.loc && d.loc.body ? t("p", "place__sub", pkStr(d.loc.region) ? d.loc.region + ", " + d.loc.body : "Near " + d.loc.body) : null));
      }
      if (d.timer) {
        const tm = d.timer;
        row.appendChild(h("div", "now__count count frame",
                          cap(tm.kind === "refinery" ? "Refinery" : tm.source === "quick" ? "Timer" : "Timer"),
                          timerFig(tm, "count__fig", live), timerMeter(tm, live),
                          h("p", "count__sub", t("b", "", (tm.where || tm.where_short || tm.label), 1), t("span", "", tm.label + " · " + tm.text, 2))));
        // A countdown many hours out is nothing to act on yet: it steps back and the next step
        // (or the place) leads, until it comes within FAR_TIMER_HOURS (then the view refits once).
        if (tm.state === "running" && num(tm.ready_ms)) {
          const isFar = (now) => tm.ready_ms - now > FAR_TIMER_HOURS * 3600000;
          let far = isFar(nowMs());
          row.classList.toggle("now__top--far", far);
          live.push((now) => {
            const f = isFar(now);
            if (f !== far) { far = f; row.classList.toggle("now__top--far", f); queueFit(); }
          });
        }
      }
      return row;
    }));
    const site = siteBlock(m.site);    // T1075
    if (site) out.push(site);
    // stage AC3 part L: an injury that stands, Combat's own line, a block of its own right
    // after the top row; it gives way at 3.1, after the notes and the other timers and before the contract
    if (pkStr(m.health)) out.push(B("health", "act__next act__next--warn now__health", m.health, (d) => cut(healthLine(d), 3.1)));
    const digest = m.here && Array.isArray(m.here.lines) ? m.here : null;      // the tables' digest (stage P5), not the plan's
    if (m.here && !digest) {
      out.push(B("here", "act__next", m.here, (d) => cut(h("p", "", h("span", "cap", "Here"), t("span", "", d.do, 4),
                                                      d.run ? h("span", "act__next-run", d.run) : null), 3)));
    }
    if (m.materials) out.push(B("mats", "now__mats frame", m.materials, (d) => cut(matsPane(d), 2)));
    const tracked = trackedOf(m);      // stage B5: the contract the game tracks, in the place of the log's
    if (tracked || m.contract) {
      out.push(B("con", "now__contract", { tracked: tracked, contract: m.contract || null }, (d, live) =>
        cut(d.tracked ? trackedCard(d.tracked, d, live) : contractCard(d.contract, "compact", null, 3.2), 3)));
    }
    const hereLines = digest ? strList(digest.lines) : [];
    const picked = m.picked && typeof m.picked === "object" && (pkStr(m.picked.ores) || pkStr(m.picked.place)) ? m.picked : null;
    const crafts = nowCrafts(m.crafts);
    if (hereLines.length || picked || crafts) {
      const here = hereLines.length ? { place: digest.place, from: digest.from, lines: hereLines.slice(0, HERE_MAX),
                                        parts: Array.isArray(digest.parts) ? digest.parts.slice(0, HERE_MAX) : null } : null;
      out.push(B("duo", "now__duo", { here: here, picked: picked, crafts: crafts }, (d) => {
        const n = h("div", "");
        if (d.here) {
          const src = PICK_SOURCE[d.here.from] || null;
          n.appendChild(fresh(hBlock("Here", [pkStr(d.here.place), src].filter(Boolean).join(" · "),
                                   hList(d.here.lines, d.here.parts, HERE_MAX), "hblk--here"), 6.5));
        }
        if (d.picked) {
          n.appendChild(fresh(hBlock("Picked", pkStr(d.picked.asof), h("ul", "hlist",
            pkStr(d.picked.ores) ? h("li", "", icon("pick"), t("span", "", d.picked.ores, 2)) : null,
            pkStr(d.picked.place) ? h("li", "", icon("pin"), t("span", "", d.picked.place, 1)) : null,
            d.crafts ? craftLines(d.crafts, true) : null), "hblk--picked"), 6));
        } else if (d.crafts) {
          // no ore or place picked: the block holds the craft lines alone, with no "as of", and is their kind itself,
          // so it leaves with them and never stands as an empty head
          n.appendChild(craftKind(hBlock("Picked", null, h("ul", "hlist", craftLines(d.crafts, false)), "hblk--picked")));
        }
        return n;
      }));
    }
    if (others.length || (m.notes && m.notes.length)) {
      out.push(B("more", "now__more", { others: others, notes: m.notes || [] }, (d, live) => {
        const row = h("div", "");
        if (d.others.length) row.appendChild(cut(h("div", "now__timers", cap("Other timers"), timerRows(d.others, live)), 4));
        if (d.notes.length) row.appendChild(cut(h("div", "now__notes", cap("Notes"), h("ul", "notes", d.notes.map((x) => t("li", "", x, 2)))), 5));
        return row;
      }));
    }
    // a service with a `picks` block: no plan is no news, the place leads (stage P5); an older one says so
    if (!picks && !hasPlan && !main && !m.materials && !m.contract && !tracked && !(b.plan && b.plan.loaded)) {
      out.push(emptyBlock("No plan loaded", "The plan's steps, materials and timers show here once there is one."));
    }
    return out;
  }

  /* What the game's records hold about the place on a planet's ground (T1075, the model's `site`, STATE.md): its people,
     where weapons are off, its pads, the services it lacks, each a labeled line of the cards' look (`.ofact`). A gain
     from the tables: a planet's town gives way at 5.9, after Here (6.5) and Picked (6) and before anything the view
     drew before; a place's services (T1079, with `src`) before all of them (SITE_LATE). */
  function siteBlock(s) {
    const rows = cbList(cbObj(s) && s.rows).filter((r) => cbStr(r.k) && cbStr(r.text)).slice(0, SITE_ROWS);
    if (!rows.length) return null;
    // T1079: at a place with services, `shops` names it for the Shops table, its way in the head's right
    const way = cbStr(s.shops) && sh.on ? { place: s.shops, name: cbStr(s.at) || "this place" } : null;
    return B("site", "now__site", { at: cbStr(s.at), town: cbStr(s.town), src: cbStr(s.src), rows: rows, way: way }, (d) => {
      const n = hBlock(d.at || "Here", d.src || "from the game's records",
        h("dl", "site", d.rows.map((r) => {
          const row = h("div", "ofact", h("dt", "", r.k), h("dd", "", t("span", "", r.text, d.src ? 3 : 2)));
          if (d.src && r.shop === true) { row.__late = true; row.dataset.group = "site-shops"; cut(row, SITE_LATE.shops); }
          return row;
        })));
      if (d.town) n.firstChild.firstChild.after(h("span", "site__town", d.town));     // T1081: the map's name, then the town's
      if (d.way) n.firstChild.appendChild(pkButton("pbtn--sm pbtn--quiet", "find", "Shops here", (e) => { if (e.detail < 2) shOpenTable(d.way); }));
      n.__late = !!d.src;              // left out of handsBeforeFit's look: the hands block need not go above it
      return fresh(n, d.src ? SITE_LATE.block : 5.9);
    });
  }

  function matsPane(d) {
    return h("div", "",
             h("h2", "label", h("span", "cap", "Materials"), t("span", "asof", d.asof)),
             h("div", "mats", d.items.map((x) => h("div", "mat" + (x.ok ? " mat--ok" : ""),
               t("p", "mat__name", x.name + (x.min_quality ? " · q" + x.min_quality + "+" : "")),
               h("p", "mat__fig", h("b", "mat__held num", x.held || "–"), h("span", "mat__need", "of " + (x.need || "?") + " " + (x.unit || ""))),
               meter(x.fill, x.ok ? "meter--ok" : ""),
               h("p", "mat__note", x.ok ? icon("check") : null, x.note || "")))),
             d.first ? t("p", "mats__first", d.first) : null);
  }

  /* Travel's quantum part (plan T1009 stage B3, design T1012 D1): the model's `qt` (STATE.md, "`travel`"), which only
     Star Citizen 5.0's stream gives. Without it, or null (not seated, no quantum drive), the "Heading to" frame is
     drawn as before. Every word, percent, time and distance is the model's, drawn as sent, and "?" for one it does not
     know; `dest` is a text of the game's, so it goes to the page as text only. */
  function qtLine(q) {                       // the drive's state under the log's lines: never toned, no state is a fault
    const word = cbStr(q.word) || "?", note = cbStr(q.note);
    return h("p", "qt-state" + (q.busy === true ? " qt-state--busy" : ""), h("span", "qt-state__k", "QT"),
             h("span", "qt-state__w" + (word === "?" ? " is-unk" : ""), word), note ? h("span", "qt-state__t", note) : null);
  }
  function qtColumn(q) {                     // the drive's figures in the clock's place; null (the jump starting too): the clock stays
    const fig = (tag, cls, x) => h(tag, cls + (x && x !== "?" ? "" : " is-unk"), x || "?");
    if (cbObj(q.spool) || cbObj(q.calibration)) {      // the model gives the two only while the drive spools or calibrates
      const row = (key, part) => {
        const p = cbObj(part) || {};
        return [h("span", "qtc__k", key), meter(p.fill, "meter--live"), fig("b", "qtc__v", cbStr(p.text))];
      };
      return h("div", "qtc", cap("Quantum drive"), row("Spool", q.spool), row("Calibration", q.calibration));
    }
    const eta = cbStr(q.eta), left = cbStr(q.distance);
    if (q.state !== "traveling" || (!eta && !left)) return null;       // a target with neither: the line's note says so
    return h("div", "dest__clock", cap("Arrival in"), fig("b", "dest__fig dest__fig--eta num", eta),
             left ? h("p", "dest__dist" + (left === "?" ? " is-unk" : ""), left + " left") : null);
  }
  function qtStaleKey() {                    // at the frame's foot while the values are the last ones
    return h("p", "stale-key", icon("warn"), RO_KEY_STALE);
  }

  function vTravel(m, b) {
    const out = [];
    out.push(B("dest", "dest frame", { dest: m.dest, since: m.since_ms, since_text: m.since_text, label: m.clock_label,
                                       from: m.from, fuel: m.fuel, obstructed: m.obstructed, qt: m.qt }, (d, live) => {
      const qt = cbObj(d.qt), named = qt ? cbStr(qt.dest) : null;      // stage B3: the game's name for the target leads the log's
      const main = h("div", "dest__main", cap("Heading to"));
      if (d.dest || named) {
        const log = d.dest || {};
        main.appendChild(lead("p", "dest__name", named || log.short || log.name, "name", 1));
        const subs = [log.name && log.name !== log.short && log.name !== named ? log.name : null, log.sub].filter(Boolean).join(" · ");
        if (subs) main.appendChild(t("p", "dest__sub", subs, 2));
      } else {
        main.appendChild(h("p", "dest__name dest__name--none", "No destination"));
        main.appendChild(h("p", "dest__sub", "No quantum target is set"));
      }
      const via = [d.from ? "From " + d.from : null, d.fuel ? "fuel estimate " + d.fuel : null].filter(Boolean).join(" · ");
      if (via && (d.dest || !named)) main.appendChild(t("p", "dest__via", via));
      if (qt) main.appendChild(qtLine(qt));
      if (d.obstructed) main.appendChild(h("p", "dest__warn", icon("warn"), "The game says the destination is obstructed"));
      const n = h("div", "", main), figures = qt ? qtColumn(qt) : null;
      if (figures) {                                                   // stage B3: the drive's figures in the clock's place
        n.appendChild(figures);
      } else if (num(d.since)) {
        const fig = h("b", "dest__fig num");
        const since = d.since;
        live.push((now) => setText(fig, hms(now - since)));
        n.appendChild(h("div", "dest__clock", cap(d.label || "Since the target was set"), fig, d.since_text ? h("p", "dest__since", d.since_text) : null));
      }
      if (qt && qt.stale === true) {
        for (const part of n.children) part.classList.add("is-stale-part");
        n.appendChild(qtStaleKey());
      }
      return n;
    }));
    // stage P5: a list built from the destination (`arrive_from` "place") is the small block "On arrival",
    // before anything the view drew before (7.5: over a control past the sixth, under the controls' steps)
    const fromPlace = m.arrive_from === "place";
    const legs = m.legs || [], arrive = fromPlace ? [] : (m.arrive || []).filter((x) => !(rigHidden() && KNOB_STEP.test(x)));
    const placeLines = fromPlace ? strList(m.arrive).slice(0, ARRIVE_MAX) : [];
    if (legs.length || arrive.length) {
      out.push(B("body", "travel__body", { legs: legs, arrive: arrive, run: m.run }, (d) => {
        const row = h("div", "");
        if (d.legs.length) {
          row.appendChild(cut(h("div", "legs frame", d.run ? cap(d.run) : null,
            h("ol", "", d.legs.map((g) => h("li", "leg leg--" + g.state,
              h("span", "leg__dot", g.state === "done" ? icon("check") : null),
              h("div", "leg__words", t("p", "leg__place", g.place + (g.gm ? " · " + g.gm + " Gm" : "")), g.why ? t("p", "leg__why", g.why, 2) : null))))), 3));
        }
        if (d.arrive.length) {
          row.appendChild(cut(h("div", "arrive frame", cap("On arrival"), h("ol", "", d.arrive.map((x) => t("li", "", x, 2)))), 2));
        }
        return row;
      }));
    }
    // stage CG2 part A1: "Your stops there" (`stops_there`, the held cargo contracts' stops at the destination),
    // after the plan's list and before the place's own "On arrival"; it gives way at 7.3, after "On arrival" (7.5)
    // stage CG2 part A2: beside it "What terminals there buy and sell" (`goods_there`, T277's words from the terminal's
    // side, each dated), its lines on up to two lines; it gives way at 7.4, before "Your stops there"
    const there = cbList(m.stops_there).map((x) => cbStr(x.text)).filter(Boolean);
    const prices = cbList(m.goods_there).map((x) => cbStr(x.text)).filter(Boolean);
    // plan T943 stage TD4 (R-G10): the pinned run's one line (`run_there.text`), the pin icon before it, last in "Your
    // stops there"; with no other line the block is drawn for it. A model without the key draws as before.
    const runThere = cbObj(m.run_there) ? cbStr(m.run_there.text) : null;
    if (there.length || prices.length || runThere) {
      const data = { at: m.dest ? (m.dest.short || m.dest.name) : null, lines: there, prices: prices };
      if (runThere) data.run = runThere;
      out.push(B("there", "cg-there", data, (d) => h("div", "",
        d.lines.length || d.run ? cut(hBlock("Your stops there", pkStr(d.at), h("ul", "hlist", d.lines.map((x) => h("li", "", icon("box"), t("span", "", x, 1))),
          d.run ? h("li", "td-there", icon("pin"), t("span", "", d.run, 1)) : null)), 7.3) : null,
        d.prices.length ? cut(hBlock("What terminals there buy and sell", "each dated",
          h("ul", "hlist", d.prices.map((x) => h("li", "", icon("sell"), t("span", "", x, 2))))), 7.4) : null)));
    }
    if (placeLines.length) {
      const parts = Array.isArray(m.arrive_parts) ? m.arrive_parts.slice(0, ARRIVE_MAX) : null;
      out.push(B("arrive", "arrive--place", { at: m.dest ? (m.dest.short || m.dest.name) : null, lines: placeLines, parts: parts },
        (d) => fresh(hBlock("On arrival", pkStr(d.at), hList(d.lines, d.parts, ARRIVE_MAX)), 7.5)));
    }
    // T1075: with no destination, where the picked ores stand on the system's ground planet (Nyx I, seen from Levski)
    const go = cbObj(m.go), goLines = go ? strList(go.lines).slice(0, ARRIVE_MAX) : [];
    if (goLines.length) {
      out.push(B("go", "arrive--place", { at: cbStr(go.at), lines: goLines },
        (d) => fresh(hBlock("Where your picks stand", d.at, hList(d.lines, null, ARRIVE_MAX)), 7.5)));
    }
    if (m.timer) {
      out.push(B("timer", "timer-line", m.timer, (tm, live) => cut(h("div", "", icon(tm.kind === "refinery" ? "flask" : "clock"),
        t("span", "", (tm.kind === "refinery" ? "Refinery: " : "") + tm.label + (tm.where_short ? " at " + tm.where_short : "") + " · " + tm.text),
        timerFig(tm, "timer-line__fig", live)), 4)));
    }
    out.push(m.controls ? controlsBlock(m.controls, 5) : handsHere(5));   // stage P2: the hands block in the strip's place
    return out;
  }

  /* Mining (plan T277 §4.6). Picked ores
     (`ores_from` "picks"): one to three are full cards, four to six half cards, all drawn. Any other
     list (the plan's targets, the place's own ores): full cards, the first MAX_ORES, the rest named
     on "Also:". The line over the cards is the model's `ores_line`, with the switch between the picks
     and the plan beside it while `picks.can_switch` is true. What gives way, the first to go first
     (`data-cut`): the ground strip (spare(): only the controls' type steps make room for it), the controls' type
     steps (CTL_SHRINK, 8), the head's chip 6, the readings list's foot 5, the refine pane 4, the cards' new lines one kind at a time (MOST 2.9, QUALITY 2.8, MODULES
     2.75, FOUND 2.7, CRAFTS 2.6, SELL 2.5: fit() drops and puts back a kind on every card at once), a control past
     the first six 2.45 (after every card line: DECISIONS PG-13, the user's answer of Dec 8; 7 in the
     other views), the compact contract 2.4, the goal pane 2.3, the row that held them 2.2, the
     controls block 2.15 (DECISIONS PG-13), the readings list (or, with no place, its one line with
     the look-alike sentence) 2, the cards after the first 1, the last first. A model from an older
     service (no `ores_line`, no `picks`) is drawn as it was. */
  function vMining(m, b) {
    const picks = picksOf(b);
    // stage P4b (NP-R17): nothing to show and a picker: the ore table stands in the view's place
    if (picks && picks.showing === null) return [B("otab", "otab", {}, pkViewRoot)];
    const out = [headBlock("mining", m.where, b, undefined, !!picks), groundBlock(m.ground)].filter(Boolean);
    const ores = m.ores || [];
    if (ores.length) {
      const fresh = "ores_line" in m;  // a service that words the line over the cards (stage P3)
      const picked = m.ores_from === "picks";
      const shown = ores.slice(0, picked ? MAX_PICKS : MAX_ORES);
      out.push(B("ores", "act__hero ores frame", {
        ores: shown, rest: ores.slice(shown.length).map((o) => o.name), from: m.ores_from,
        line: fresh ? m.ores_line || null : undefined, fresh: fresh,
        half: picked && shown.length > MAX_ORES, sw: switchOf(b && b.picks),
      }, (d) => {
        const n = h("div", "");
        if (d.line || d.sw) {
          n.appendChild(h("div", "ores__top", d.line ? t("p", "ores__from", d.line) : null, d.sw ? switchButton(d.sw) : null));
        } else if (!d.fresh && d.from === "spot") {
          n.appendChild(h("p", "ores__from", "No plan targets: the most common ores at this spot"));
        }
        // two full cards to a row only when there are two: one card spans the region, as the built
        // card did (the mockup's one-card screen has no grid; review T343 F-single)
        const cards = h("div", "ores__cards" + (d.half ? " ores--half" : d.fresh && d.ores.length > 1 ? " ores--grid" : ""));
        d.ores.forEach((o, i) => {
          const ore = oreCard(o, d.half);
          if (i > 0) countRow(ore, 1, o.name || "an ore");
          cards.appendChild(ore);
        });
        n.appendChild(cards);
        // the ores past the drawn ones, and any the fit drops, are named: "Also: Beryl, Gold"
        n.appendChild(moreLine("p", "ores__more clamp1", "names", d.rest));
        return n;
      }));
    } else {
      out.push(emptyBlock("No ores to show", "The plan names no target ores, and this spot is not in the ore table."));
    }
    // The scan readings list (or, at a spot the ore table lacks, its one-line note) stands under the
    // hero and replaces the look-alike sentence: its marks say the same, in place. With no place
    // (`spot` null) the note and the look-alike sentence stand there together, and go together. A
    // model from an older service has neither key, and the view is drawn as it was.
    const listed = !!(m.scan && Array.isArray(m.scan.groups) && m.scan.groups.length);
    if (listed) out.push(scanBlock(m.scan, 2, false));
    else if (m.scan_note && "spot" in m && m.spot === null) out.push(noPlaceBlock(m.scan_note, m.alike, 2, !!picks));
    else if (m.scan_note) out.push(scanNote(m.scan_note, 2));
    const alike = listed || m.scan_note ? null : m.alike;
    const left = m.goal || m.contract;
    const right = alike || m.refine;
    if (left || right) {
      out.push(B("main", "act__main", { goal: m.goal, contract: m.contract, alike: alike, refine: m.refine }, (d) => {
        const row = h("div", "");
        if (d.goal) {
          row.appendChild(cut(h("div", "goal frame",
            h("h2", "label", h("span", "cap", "Goal"), t("span", "asof", d.goal.asof)),
            needRows(d.goal.items), d.goal.first ? t("p", "goal__next", d.goal.first, 2) : null), 2.3));
        }
        if (d.contract) row.appendChild(cut(contractCard(d.contract, "compact"), 2.4));
        if (d.alike || d.refine) {
          const ref = cut(h("div", "act__ref frame"), 4);
          if (d.alike) ref.appendChild(h("div", "ref", cap("Look-alikes here"), t("p", "", d.alike, 3)));
          if (d.refine) ref.appendChild(refinePane(d.refine));
          row.appendChild(ref);
        }
        return cut(row, 2.2);
      }));
    }
    out.push(m.controls ? controlsBlock(m.controls, 2.15, 2.45) : handsHere(2.15, 2.45)); // PG-13: after the row, before the list;
                                                                     // a control past the sixth after the cards' lines
    return out;
  }

  /* What stands around here (T1075): on a planet whose ores are listed by their ground (Nyx I), each ground near the town
     the log has the user at, by the name the star map shows with its own after it, small (T1081; the model's `ground`,
     STATE.md), its share of the land and the ores that stand on it, the
     picked ones with the readings list's diamond. It stands right under the head, unframed, and costs no block and no line
     (spare(), T1139; at 4.5, its level until then, it stood in the place of the readings list's foot, 5). */
  function groundBlock(g) {
    const rows = cbList(cbObj(g) && g.rows).filter((r) => cbStr(r.ground)).slice(0, 8);
    if (!rows.length) return null;
    return B("ground", "grnd", { title: cbStr(g.title), town: cbStr(g.town), rows: rows }, (d) => spare(h("dl", "",
      d.title ? h("div", "grnd__t", h("dt", "", h("span", "cap", d.title), d.town ? h("span", "site__town", d.town) : null)) : null,
      d.rows.map((r) => h("div", "grnd__i", h("dt", "cap", r.ground, cbStr(r.share) ? [" ", h("b", "num", r.share)] : null),
        h("dd", "", cbList(r.ores).filter((o) => cbStr(o.name)).map((o) => (o.picked === true
          ? h("span", "scan__k scan__k--target", h("i", "scan__m"), o.name) : h("span", "", o.name)))))))));
  }

  /* The switch over Mining's cards: the other list, while both a plan's targets and
     picks stand (`picks.can_switch`). Null otherwise, and with no `picks` block (an older service). */
  function switchOf(pk) {
    if (!pk || typeof pk !== "object" || pk.can_switch !== true) return null;
    const names = (xs) => (Array.isArray(xs) ? xs : []).map((x) => (x && typeof x === "object" ? x.ore : x))
      .filter((x) => typeof x === "string" && x);
    if (pk.showing === "picks") return { show: "plan", text: "Back to the plan: " + names(pk.plan_targets).join(", ") };
    if (pk.showing === "plan") return { show: "picks", text: "Show my picks: " + names(pk.ores).join(", ") };
    return null;
  }
  /* One click sends the change; the label and the cards change only when a message carries it. */
  function switchButton(sw) {
    const btn = h("button", "pick swl", icon("live"), t("span", "pick__t", sw.text));
    btn.type = "button";
    btn.addEventListener("click", (e) => change("/api/picks/show", { show: sw.show }, btn, "The view", null, e));
    return btn;
  }

  /* An ore's card: the built card (name, tier line, Take / Skip, the readings) and its new lines.
     `half`: the dense form of four to six picks. A hand or ROC ore has one reading
     with no chance: no meter. */
  const TIER_ONE_LINE = 60;            // a longer tier line (the towns behind an ore's ground, T1075) may take a second line
  function oreCard(o, half) {
    const rule = o.take || o.skip ? h("div", "ore__rule",
      o.take ? h("span", "q q--take", icon("ok"), h("span", "q__k", "Take"), h("b", "num", o.take)) : null,
      o.skip ? h("span", "q q--skip", icon("x"), h("span", "q__k", "Skip below"), h("b", "num", o.skip)) : null) : null;
    const reads = (o.reads || []).slice(0, 3);
    const one = reads.length === 1 && (reads[0].chance === null || reads[0].chance === undefined);
    return h("div", "ore" + (half ? " ore--half" : ""),
      h("div", "ore__head", t("h2", "ore__name", o.name), o.tier_text ? t("span", "ore__tier", o.tier_text, o.tier_text.length > TIER_ONE_LINE ? 2 : 1) : null, rule),
      reads.length
        ? h("div", "reads" + (one ? " reads--one" : ""), reads.map((r) => h("div", "read" + (r.top ? " read--top" : "") + (one ? " read--one" : ""),
            h("p", "read__fig num", r.scan),
            one ? h("p", "read__sub", h("span", "", r.rocks_text))
                : h("p", "read__sub", h("span", "", r.rocks_text), meter(r.chance), h("span", "num", r.chance_text)))))
        : h("p", "ore__none", o.known === false ? "Not in the ore table: no scan figures" : "No scan figures for this spot"),
      oreFacts(o, half));
  }

  /* A card's new lines: SELL and FOUND in the first column, CRAFTS, QUALITY and MOST
     in the second; a half card has SELL, FOUND and CRAFTS only, in one column. MODULES (T552, T559)
     is the first column's last line: the ladder under SELL on a full card, the set alone after BEST
     on a half card (oreFacts below). Each is a kind
     (`data-group`) that fit() drops from every card at once and puts back on every card at once,
     at its level. A line whose key is null or missing is not drawn; with none, nothing is. Every
     figure, date and name is the model's: the page lays them out with its fixed words. */
  const FACT_CUT = { most: 2.9, quality: 2.8, modules: 2.75, found: 2.7, best: 2.7, spots: 2.7, crafts: 2.6, sell: 2.5 };

  // [alone: ores]
  /* An ore's best spots (T525, T536; DECISIONS PG-21, option B), as the
     model sends them (`best_spots`, STATE.md "Best spots"): ranked by the model, the page ranks
     nothing and words only its fixed labels. bsOf(x): the block with its spots (three at most), or
     null when it has none to draw (a null, a missing key, no spot), and then the card keeps FOUND as
     it was. */
  function bsOf(x) {
    const b = x && typeof x === "object" && !Array.isArray(x) ? x : null;
    if (!b || !Array.isArray(b.spots)) return null;
    const spots = b.spots.filter((s) => s && typeof s === "object" && typeof s.name === "string" && s.name).slice(0, 3);
    return spots.length ? Object.assign({}, b, { spots: spots }) : null;
  }
  const BS_NO_REF = "The nearest refinery is not known: the spot has no position, or its system has no refinery with one";
  /* The spot list: a head (BEST SPOTS, "3 of 12", GRADE and its range, a spot's own range beside it
     where a location changes it), "Not in <system>: the best spots elsewhere" when none of the spots
     is in the place's system, then one row per spot on the list's seven columns (spot with its body,
     system, share, the odds at the floor, the nearest refinery, its distance, its bonus with its
     date). An unknown is "?" (no nearest refinery: its distance and bonus empty) or "no report" (no
     bonus), never another figure in its place. A `div` holding a `dt` and a `dd`, so that it may
     stand in a card's `dl`. */
  function spotList(bs) {
    const str = (x) => (typeof x === "string" && x ? x : null);
    const obj = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : null);
    const head = h("dt", "bsl__head", h("span", "cap", "Best spots"), str(bs.count) ? h("span", "bsl__n num", bs.count) : null);
    if (str(bs.grade)) {
      const own = bs.spots.filter((s) => str(s.grade) && s.grade !== bs.grade).map((s) => s.grade + " at " + s.name);
      head.appendChild(h("span", "bsl__grade", h("span", "cap", "Grade"), h("b", "num", bs.grade),
                         own.length ? h("span", "bq", "(" + own.join(", ") + ")") : null));
    }
    const note = bs.in_system === false && str(bs.system) ? h("p", "bsl__note", "Not in " + bs.system + ": the best spots elsewhere") : null;
    const rows = bs.spots.map((s) => {
      const body = str(s.body) && s.body !== s.name ? s.body : null;
      const name = h("span", "bsl__name", h("b", "", s.name), body ? [" ", h("span", "bsl__body", body)] : null);
      name.title = name.textContent;
      const odds = h("span", "bsl__odds", str(s.odds) ? [str(bs.floor_text) ? [h("span", "bsl__t num", bs.floor_text), " "] : null,
                                                         h("span", "num", s.odds)] : null);
      const r = obj(s.refinery);
      let ref, dist, bonus;
      if (r && str(r.name)) {
        ref = h("span", "bsl__ref", r.name);
        ref.title = r.name;
        dist = h("span", "bsl__d num", str(r.distance));
        const tone = num(r.bonus_value) ? (r.bonus_value > 0 ? " pos" : r.bonus_value < 0 ? " neg" : "") : "";
        bonus = h("span", "bsl__bonus", str(r.bonus)
          ? [h("b", "num" + tone, r.bonus), str(r.date) ? [" ", h("span", "fdate", "(" + r.date + ")")] : null]
          : h("span", "rfn__nob", "no report"));
      } else {
        ref = h("span", "bsl__ref", "?");
        ref.title = BS_NO_REF;
        dist = h("span", "bsl__d num");
        bonus = h("span", "bsl__bonus");
      }
      return h("li", "bsl__row", name, h("span", "bsl__sys", str(s.system)), h("span", "bsl__share num", str(s.share)), odds, ref, dist, bonus);
    });
    return h("div", "bsl", head, h("dd", "", note, h("ol", "bsl__list", rows)));
  }
  // [alone: end]
  /* A half card's BEST line, in FOUND's place (the design's compact line, both options): each spot
     with its body and, outside the place's system, its system in brackets and its share, then "+N
     more"; "Not in <system>:" first, quiet, when none is in the place's system. Two lines at most,
     the whole line in the title. */
  function bestLine(bs) {
    const str = (x) => (typeof x === "string" && x ? x : null);
    const parts = bs.spots.map((s) => {
      const bits = [str(s.body) && s.body !== s.name ? s.body : null, str(s.system) && s.system !== bs.system ? s.system : null].filter(Boolean);
      return s.name + (bits.length ? " (" + bits.join(", ") + ")" : "") + (str(s.share) ? " " + s.share : "");
    });
    if (num(bs.total) && bs.total > bs.spots.length) parts.push("+" + Math.floor(bs.total - bs.spots.length) + " more");
    const lead = bs.in_system === false && str(bs.system) ? "Not in " + bs.system + ": " : "";
    const text = parts.join(" · ");
    const v = h("span", "clamp2", lead ? h("span", "bq", lead) : null, text);
    v.title = lead + text;
    return v;
  }
  /* An ore's mining modules (T552, T559; DECISIONS PG-22, option B), as the model
     sends them (`modules`, STATE.md "Mining modules"): the modules to fit in the laser
     reference/mining.hand.json names as fitted, one for each of its slots (the Golem Teach's Special's
     Pitman since Dec 10, 2026: two, DECISIONS PG-26; a laser of one slot, as the Hofstede-S1 of PG-24, one), and up to two sets to change to when a rock reads impossible,
     each with how much heavier a rock it breaks than the default set. The block carries no words: the page writes them, rounds each ratio
     to one decimal and writes "×". modWords(m): {kind, title, set, reach, rungs, how}, kind "ship",
     "none" (mined by hand or with a ground vehicle: no module applies) or "unknown" (null, or a block of
     another shape: "?", the reason in the title, never the default pair in its place). A hand or vehicle
     ore's block names the vehicle the user owns for it (`tool`, the ATLS GEO; T657 plan 5.5, stage W,
     the user's yes of Dec 12): "None mined with the ATLS GEO" for a vehicle ore, and in a hand ore's
     title the vehicle at reduced power after the hand tool; the name is the block's, never the page's.
     An older block with no `tool` keeps the words from before ("None mined with a ROC"). The gadget
     (the Sabir) is in the title only, never on the line: the last resort, with the set its `with` names
     (DECISIONS PG-28), or "A Sabir on the rock: N times." for an older block with no `with`. */
  const MOD_UNKNOWN = "Not known: the module table has no entry for this ore, or it did not load";
  const modR1 = (x) => (Math.round(x * 10) / 10).toFixed(1);
  const modNames = (x) => Array.isArray(x) && x.length > 0 && x.every((s) => typeof s === "string" && s);
  function modRungTitle(r) {
    const f = r.fire.length;
    const which = !f ? " (always on)" : f >= r.modules.length ? ", fired," : " (" + r.fire.join(" and ") + " fired)";
    return r.modules.join(" + ") + which + " breaks a rock " + modR1(r.ratio) + " times as heavy";
  }
  function modWords(m) {
    if (!m || typeof m !== "object" || Array.isArray(m)) return { kind: "unknown", title: MOD_UNKNOWN };
    const tool = typeof m.tool === "string" && m.tool ? m.tool : null;
    if (m.mode === "hand") {
      return { kind: "none", how: "mined by hand", title: "Mined by hand (the Multi-Tool with the OreBit)" +
               (tool ? ", or with the " + tool + " at reduced power" : "") + ": no module applies" };
    }
    if (m.mode === "vehicle") {
      if (tool) return { kind: "none", how: "mined with the " + tool, title: "Mined with the " + tool + ", not with the ship laser: no module applies" };
      return { kind: "none", how: "mined with a ROC", title: "Mined with a ROC or ATLS GEO, not with the ship laser: no module applies" };
    }
    if (m.mode !== "ship" || !modNames(m.setup)) return { kind: "unknown", title: MOD_UNKNOWN };
    const set = m.setup.join(" + ");
    const reach = num(m.reach) && m.reach > 0 ? "to " + (Math.round(m.reach / 100) * 100).toLocaleString("en-US") + " mass" : null;
    const rungs = (Array.isArray(m.harder) ? m.harder : []).filter((r) => r && typeof r === "object" && modNames(r.modules) && num(r.ratio))
      .slice(0, 2).map((r) => ({ modules: r.modules, ratio: r.ratio, fire: modNames(r.fire) ? r.fire : [] }));
    const base = m.setup.length === 2 && m.setup[0] === m.setup[1] ? "two " + m.setup[0] : set;
    let title = "Fit " + set + (reach ? ": it breaks a rock " + reach : "") + ".";
    if (rungs.length) title += " If a rock reads impossible: " + rungs.map(modRungTitle).join("; then ") + ", against " + base + ".";
    const g = m.gadget && typeof m.gadget === "object" ? m.gadget : null;
    if (g && typeof g.name === "string" && g.name && num(g.ratio)) {
      if (modNames(g.with)) {
        // the last resort (PG-28): the gadget on the rock with the rung `with` names in the laser, fired as that rung fires
        const r = rungs.find((x) => x.modules.join(" + ") === g.with.join(" + "));
        const f = r ? r.fire.length : 0;
        const fired = !f ? "" : f >= g.with.length ? " fired" : " (" + r.fire.join(" and ") + " fired)";
        title += " Last resort: a " + g.name + " on the rock, with " + g.with.join(" + ") + fired + ", breaks a rock " + modR1(g.ratio) + " times as heavy.";
      } else {
        title += " A " + g.name + " on the rock: " + modR1(g.ratio).replace(/\.0$/, "") + " times.";
      }
    }
    return { kind: "ship", set: set, reach: reach, rungs: rungs, title: title };
  }
  /* A pair as drawn: the names joined by " + ", a FIRED tag after each fired name; two of one name, both
     fired, carry one tag after the pair. An always-on module carries nothing. Each name is a box of its
     own, so the ladder may wrap a pair between its names, never inside one. */
  function modPair(mods, fire) {
    const fired = fire.slice();
    const tag = () => h("span", "omod__fire", "Fired");
    if (mods.length === 2 && mods[0] === mods[1] && fired.filter((f) => f === mods[0]).length >= 2) {
      return [h("span", "omod__pair", mods[0]), " + ", h("span", "omod__pair", mods[1]), " ", tag()];
    }
    const out = [];
    mods.forEach((x, i) => {
      if (i) out.push(" + ");
      out.push(h("span", "omod__pair", x));
      const k = fired.indexOf(x);
      if (k >= 0) { fired.splice(k, 1); out.push(" ", tag()); }
    });
    return out;
  }
  /* The value, in one of three forms (`form`, the class omod__v--<form>), the set first and never cut
     in each (with the mass it breaks when the model sends one). "ladder" (a full card; design option B,
     T559): the set on its line, then each rung on a line of its own, "if impossible" before the first
     and "then" before the second; a rung too long for the column wraps between words, never inside a
     name, a tag or a figure. "line" (the ore table's open row): one line, each rung whole in a box of
     its own, "if impossible:" inside the first and "·" before the second; a rung the width cannot hold
     wraps out of sight (the stylesheet's one-line box), the last first. "set": the set alone (a half
     card, never wide enough for a rung). The whole line, every rung and the gadget, is in the title. */
  function modValue(w, form) {
    const v = h("span", "omod__v omod__v--" + form);
    v.title = w.title;
    if (w.kind === "unknown") return add(v, [h("span", "omod__set", h("b", "", "?"))]);
    if (w.kind === "none") return add(v, [h("span", "omod__set", h("b", "", "None"), " ", h("span", "bq", w.how))]);
    v.appendChild(h("span", "omod__set", h("b", "", w.set), w.reach ? [" ", h("span", "bq num", w.reach)] : null));
    if (form !== "set") {
      const rungLead = (i) => (form === "ladder" ? (i ? "then" : "if impossible") : (i ? "·" : "if impossible:"));
      w.rungs.forEach((r, i) => v.appendChild(h("span", "omod__rung", h("span", "bq", rungLead(i)), " ",
                                                 modPair(r.modules, r.fire), " ", h("b", "num omod__x", "×" + modR1(r.ratio)))));
    }
    return v;
  }
  function oreFacts(o, half) {
    const fact = (kind, label, value) => {
      const n = h("div", "ofact", h("dt", "", label), h("dd", "", value));
      n.dataset.group = kind;
      return cut(n, FACT_CUT[kind]);
    };
    const words = (x) => typeof x === "string" && x ? x : null;
    let sell = null;
    const s = o.sell && typeof o.sell === "object" ? o.sell : null;
    if (s && words(s.price)) {
      // the date right after the price: a long place is what the ellipsis cuts, never the date
      const v = h("span", "clamp1", h("b", "", s.price), words(s.date) ? [" ", h("span", "fdate", "(" + s.date + ")")] : null,
                  words(s.at) ? " at " + s.at : null);
      v.title = v.textContent;
      sell = fact("sell", "Sell", v);
    }
    // the best spots take FOUND's place (T536): a half card's BEST line, a full card's spot list
    // across the card under the two columns; with no spot to draw, FOUND as before
    const bs = bsOf(o.best_spots);
    let found = null, list = null;
    if (bs && half) found = fact("best", "Best", bestLine(bs));
    else if (bs) {
      list = spotList(bs);
      list.dataset.group = "spots";
      cut(list, FACT_CUT.spots);
    }
    const fl = !bs && Array.isArray(o.found) ? o.found.filter((x) => x && words(x.name)) : [];
    if (fl.length) {
      const parts = fl.map((x) => x.name + (words(x.share) ? " " + x.share : ""));
      if (num(o.found_more) && o.found_more >= 1) parts.push("+" + Math.floor(o.found_more) + " more");
      found = fact("found", "Found", t("span", "", parts.join(" · "), 2));
    }
    const c = o.crafts && typeof o.crafts === "object" ? o.crafts : null;
    const line = (kind, label, v, lines) => (words(v) ? fact(kind, label, t("span", "", v, lines)) : null);
    const one = [sell, found].filter(Boolean);
    const two = c ? [line("crafts", "Crafts", c.line, 2), half ? null : line("quality", "Quality", c.quality, 1),
                     half ? null : line("most", "Most", c.most, 1)].filter(Boolean) : [];
    // MODULES (T552; design option B since T559, DECISIONS PG-22): the first column's last line, after
    // SELL (and FOUND) on a full card, the ladder; after BEST (or FOUND) on a half card, the set alone.
    // With no SELL the column holds MODULES alone. A model from before T544 (no `modules` key) draws
    // none; a null block draws "?".
    if (o && typeof o === "object" && "modules" in o) {
      const mod = fact("modules", "Modules", modValue(modWords(o.modules), half ? "set" : "ladder"));
      mod.classList.add("omod");
      one.push(mod);
    }
    if (!one.length && !two.length && !list) return null;
    return h("dl", "ofacts", one.length ? h("div", "ofacts__col", one) : null, two.length ? h("div", "ofacts__col", two) : null, list);
  }

  /* With no place: the note where the readings list would stand, and the look-alike sentence with
     it; one block, so the two go together. */
  function noPlaceBlock(note, alike, prio, pick) {
    return B("scan", "noplace", { note: note, alike: alike || null, pick: !!pick }, (d) => cut(h("div", "",
      h("div", "oreline frame", icon("pin"), t("p", "", d.note, 2),
        d.pick ? pkButton("pbtn--sm pbtn--quiet", "pin", "Pick a place", (e) => { if (e.detail < 2) pkOpenPlaces("view"); }) : null),
      d.alike ? t("p", "alike", d.alike, 3) : null), prio));
  }

  /* The scan readings list, one block for the Mining and the Salvage view: a
     title with its key on the right, the rows as a sorted list that runs down each column and on to
     the next (number, what it is, how many), a caption opening each place's rows where a spot is
     two places, and a quiet foot the fit drops first. A key explains each mark on screen; it is
     drawn when a row is a plan target or rows were left out ("and N more", last). */
  function scanBlock(s, prio, wordy) {
    return B("scan", "scan frame" + (wordy ? " scan--words" : ""), s, (d) => {
      const groups = (d.groups || []).filter((g) => g && Array.isArray(g.rows) && g.rows.length);
      const all = groups.flatMap((g) => g.rows);
      const anyT = all.some((r) => r.target), anyN = all.some((r) => r.near);
      const more = num(d.more) && d.more > 0 ? h("span", "scan__k", "and " + d.more + " more") : null;
      // Two targets that read alike keep their diamonds; the key names the pair ("Gold, Bexalite
      // within 1%"), so it never says "none within 1%" while two of them do.
      const pairs = anyT && Array.isArray(d.pairs) ? d.pairs.filter((x) => typeof x === "string" && x).slice(0, 3) : [];
      const key = anyT || more ? h("span", "scan__key",
        // the marked rows' word is the model's ("picked", "plan target"); an older service sends none
        anyT ? h("span", "scan__k scan__k--target", h("i", "scan__m"), typeof d.target_word === "string" && d.target_word ? d.target_word : "plan target") : null,
        anyN ? h("span", "scan__k scan__k--near", h("i", "scan__m"), "within 1% of a target") : null,
        pairs.map((x) => h("span", "scan__k scan__k--pair", x + " within 1%")),
        anyT && !anyN && !pairs.length ? h("span", "scan__k", "none within 1%") : null,
        more) : null;
      const n = h("section", "",
        h("h2", "scan__title cap", t("span", "scan__name", d.title), key),
        h("ol", "scan__list", groups.map((g) => [g.label ? h("li", "scan__sub cap", g.label) : null,
          g.rows.map((r) => h("li", "scan__row" + (r.target ? " scan__row--target" : r.near ? " scan__row--near" : ""),
            h("i", "scan__m"), h("b", "scan__n num", r.scan), t("span", "scan__what", r.name),
            r.count ? h("span", "scan__x num", r.count) : null))])),
        d.foot ? cut(t("p", "scan__foot", d.foot, 2), 5) : null);
      return cut(n, prio);
    });
  }
  /* In the list's place where the spot is not in the ore table: one quiet line. */
  function scanNote(text, prio) {
    return B("scan", "scan--none", text, (d) => cut(h("div", "", h("p", "", h("span", "cap", "Readings here"), t("span", "", d, 2))), prio));
  }

  function refinePane(r) {
    return h("div", "ref", cap("Refine" + (r.method ? " · " + r.method : "")),
             (r.rows || []).map((x) => h("p", "rrow", t("span", "rrow__k", x.ore), t("span", "rrow__at", x.at),
               x.bonus ? h("b", "num" + (x.positive ? " pos" : " neg"), x.bonus) : h("span", "rrow__nob", "no report"))),
             (r.rows || []).some((x) => x.date) ? h("p", "ref__foot", "Bonuses crowd-reported: " +
               Array.from(new Set(r.rows.filter((x) => x.date).map((x) => dateWords(x.date)))).join(", ")) : null);
  }

  function vSalvage(m, b) {
    const out = [headBlock("salvage", m.where, b)];
    if (m.goal || m.hold) {
      out.push(B("hero", "act__hero figs frame", { goal: m.goal, hold: m.hold }, (d) => {
        const n = h("div", "");
        if (d.goal) n.appendChild(fig(d.goal.title || "Goal", d.goal.held || "–", "of " + (d.goal.need || "?") + " " + (d.goal.unit || ""),
                                      d.goal.sub, { cls: "fig--main", meter: d.goal.fill }));
        if (d.hold) n.appendChild(fig(d.hold.title || "Hold", d.hold.scu || "–", "SCU", d.hold.sub));
        return n;
      }));
    }
    if (m.next) out.push(B("next", "act__next", m.next, (d) => h("p", "", h("span", "cap", "Next"), t("span", "", d, 2))));
    // The salvage readings: under "Next", above the contract and the sell pane; the sell pane (4)
    // and the controls (3, later) go before it, the contract and the goal figures after it.
    if (m.scan && Array.isArray(m.scan.groups) && m.scan.groups.length) out.push(scanBlock(m.scan, 3, true));
    if (m.contract || m.sell) {
      out.push(B("main", "act__main", { contract: m.contract, sell: m.sell }, (d) => {
        const row = h("div", "");
        if (d.contract) row.appendChild(contractCard(d.contract, "normal"));
        // stage P5: a `sell` from the tables has `lines` (dated, worded by the model): the small block, before
        // anything the view drew before (7.5); a plan's `sell` is the pane as built
        const lines = d.sell ? strList(d.sell.lines) : [];
        if (lines.length) row.appendChild(fresh(hBlock(d.sell.title || "Sell", pkStr(d.sell.asof), hList(lines, null, lines.length, "sell")), 7.5));
        else if (d.sell) row.appendChild(cut(h("div", "act__ref frame", sellPane(d.sell)), 4));
        return cut(row, 2);
      }));
    }
    if (!m.goal && !m.hold && !m.contract && !m.sell) {
      out.push(emptyBlock("No salvage goal in the plan", "The log cannot see what is scraped: the goal, the hold and where to sell come from the plan and the ship."));
    }
    out.push(m.controls ? controlsBlock(m.controls, 3) : handsHere(3));
    return out;
  }

  function sellPane(s) {
    return h("div", "ref", cap(s.title || "Sell"),
             (s.rows || []).map((x) => h("p", "rrow", t("span", "rrow__k", x.what), t("span", "rrow__at", x.note || ""),
               x.price ? h("b", "num", x.price) : h("span", "rrow__nob", "no price"))),
             s.foot ? t("p", "ref__foot", s.foot) : null);
  }

  // ---- Combat's records (stage CB2 part A) ---------------------------------------
  /* What the game's records say about the contract Combat shows, and the picked families' cards (DECISIONS
     VW-36; rulings U85 to U90). Every word
     is the model's: the page places it, under the design's fixed captions ("Site", "Site's people",
     "Can be at", "Fit", "Recent", the cards' fact names). A line is toned exactly when its `tone` key is
     "warn" (or "bad"), never by its words (U87): a toned line stands in the caution band under the
     contract card and never gives way; the same line untoned stands in the records pane, which gives
     way at 2.7, unless it holds an untoned site line (then its other lines give way one by one, the
     last first, counted on its "+N more" with `expect_more` as the base). A model without these keys
     (a service from before stage CB1) draws Combat as it was. */
  const cbObj = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : null);
  const cbList = (x) => (Array.isArray(x) ? x.filter((y) => cbObj(y)) : []);
  const cbStr = (x) => (typeof x === "string" && x ? x : null);
  const cbToned = (tone) => tone === "warn" || tone === "bad";
  // an `expect` line's icon by its `kind` (a key, not a word): any other kind the dot
  const CB_KIND_ICON = new Map([["waves", "target"], ["escape", "jump"], ["group", "ship"], ["people", "walk"], ["partial", "coin"]]);
  /* One line of facts: an icon, an optional caption (`k`), an optional group name, the text, two lines
     at most with the whole in its title. Toned "warn": the warn icon and the band's look; "bad": the bad
     bar. `extra` "cln--site": the held neutral line. */
  function cbLine(text, tone, ic, k, name, extra) {
    const body = h("span", "cln__t clamp2", k ? h("span", "cln__k", k) : null, name ? [h("b", "cln__n", name + ":"), " "] : null, text);
    body.title = (k ? k + " " : "") + (name ? name + ": " : "") + text;
    const cls = "cln" + (tone === "warn" ? " cln--warn" : tone === "bad" ? " cln--bad" : "") + (extra ? " " + extra : "");
    return h("li", cls, icon(tone === "warn" ? "warn" : ic), body);
  }
  function cbExpectIcon(kind) {
    return CB_KIND_ICON.has(kind) ? CB_KIND_ICON.get(kind) : "dot";
  }
  /* The caution band's lines: the toned ones, in the model's order (`group`, `site.where`, `site.own`,
     `marks`, each `harm` line, then any toned `expect` line). The site's where line carries "Site"; the
     own line no caption (its words say it). */
  function cbWarns(br) {
    const out = [];
    const g = cbObj(br.group), s = cbObj(br.site), mk = cbObj(br.marks);
    if (g && cbStr(g.text) && cbToned(g.tone)) out.push(cbLine(g.text, g.tone, "dot"));
    if (s && cbStr(s.where) && cbToned(s.where_tone)) out.push(cbLine(s.where, s.where_tone, "pin", "Site"));
    if (s && cbStr(s.own) && cbToned(s.own_tone)) out.push(cbLine(s.own, s.own_tone, "walk"));
    if (mk && cbStr(mk.text) && cbToned(mk.tone)) out.push(cbLine(mk.text, mk.tone, "eye"));
    for (const x of cbList(br.harm)) if (cbStr(x.text) && cbToned(x.tone)) out.push(cbLine(x.text, x.tone, "x"));
    for (const e of cbList(br.expect)) {
      if (cbStr(e.text) && cbToned(e.tone)) out.push(cbLine(e.text, e.tone, cbExpectIcon(e.kind), null, cbStr(e.name)));
    }
    return out;
  }
  /* The contract's column: the card, then the band directly under it. With no toned line there is no
     band and the card stands alone, as before stage CB2 (in a ship nothing is toned). */
  /* The contract card's counted lines ("2 more above", "+ 1 more") give way one level after the rows
     they count (1.9, the rows' 2 being Combat's last level), in Combat only (the lead's ruling, Dec 8,
     on stage CB2 part A: the card's "Objective N of M" already says where the player stands). They stay
     wherever the room holds them, and go only where the band and the held records pane, which never
     give way, leave no room for them (an on-foot contract in landscape with the hand-pick bar). Every
     other view's card keeps them. */
  function cbCounted(card) {
    for (const n of card.querySelectorAll(".objs > .obj--cut")) cut(n, 1.9);
    return card;
  }
  function cbColumn(card, br) {
    const warns = br ? cbWarns(br) : [];
    return warns.length ? h("div", "combat__col", card, h("ul", "cwarn", warns)) : card;
  }
  /* The records pane ("From the game's records"): the untoned lines of the same kinds, then `expect`.
     Held while it holds an untoned site line (the lead's ruling, Dec 8: a site line that vanished
     would read as all clear): then that line never gives way and each other line goes where the pane
     would, at 2.7, counted. Past the third `expect` line a line goes at 6.5, the partial-pay line at
     6.6. Null when it would hold no line. */
  function cbRecords(br) {
    const g = cbObj(br.group), s = cbObj(br.site), mk = cbObj(br.marks);
    const where = s && cbStr(s.where) && !cbToned(s.where_tone) ? s.where : null;
    const own = s && cbStr(s.own) && !cbToned(s.own_tone) ? s.own : null;
    const held = !!(where || own);
    const lc = held ? 2.7 : null;
    const row = (n, c) => (c ? countRow(n, c) : n);
    const L = [];
    if (g && cbStr(g.text) && !cbToned(g.tone)) L.push(row(cbLine(g.text, null, "dot"), lc));
    if (where) L.push(cbLine(where, null, "pin", "Site", null, "cln--site"));
    if (own) L.push(cbLine(own, null, "walk", "Site's people", null, "cln--site"));
    if (s && cbStr(s.candidates)) L.push(row(cbLine(s.candidates, null, "pin", "Can be at"), lc));
    if (mk && cbStr(mk.text) && !cbToned(mk.tone)) L.push(row(cbLine(mk.text, null, "eye"), lc));
    for (const x of cbList(br.harm)) if (cbStr(x.text) && !cbToned(x.tone)) L.push(row(cbLine(x.text, null, "x"), lc));
    cbList(br.expect).forEach((e, i) => {
      if (!cbStr(e.text) || cbToned(e.tone)) return;
      const c = e.kind === "partial" ? 6.6 : i >= 3 ? 6.5 : lc;
      L.push(row(cbLine(e.text, null, cbExpectIcon(e.kind), null, cbStr(e.name)), c));
    });
    if (!L.length) return null;
    const more = moreLine("p", "cbr__more", "below", br.expect_more);
    more.dataset.word = "";                    // the design's form: "+12 more"
    writeMoreOne(more);
    const pane = h("section", "ref cbr", cap(cbStr(br.caption) || ""), h("ul", "cbr__list", L), more);
    return held ? pane : cut(pane, 2.7);
  }
  /* The tally's second row (ruling U90): FIT, the class's stock fit (`ship.fit`'s three words, then
     where they are from, muted; none when null, and none while downed), and RECENT, the last ships
     (`tally.recent`: what, the ship, its time; "bad" in the bad tone). FIT goes at 6.4, a RECENT row at
     6.3, the oldest first. */
  function cbTallyRows(ship, tally, downed) {
    const rows = [];
    const f = !downed && cbObj(ship) ? cbObj(ship.fit) : null;
    const fit = f ? [f.guns, f.missiles, f.shields].filter(cbStr) : [];
    if (fit.length) {
      rows.push(cut(h("div", "ofact", h("dt", "", "Fit"),
                      h("dd", "", h("span", "", fit.join(" · ")), cbStr(f.from) ? h("span", "tally__from", f.from) : null)), 6.4));
    }
    cbList(cbObj(tally) ? tally.recent : null).slice(0, 3).filter((r) => cbStr(r.what)).forEach((r, i) => {
      const rec = h("span", "trec" + (r.tone === "bad" ? " trec--bad" : ""), h("b", "trec__w", r.what),
                    cbStr(r.ship) ? h("span", "", r.ship) : null, cbStr(r.text) ? h("span", "fdate", r.text) : null);
      rows.push(cut(h("div", "ofact", h("dt", "", i ? "" : "Recent"), h("dd", "", rec)), 6.3));
    });
    return rows.length ? h("dl", "tally__x", rows) : null;
  }
  /* A picked family's card (ruling U89): the head (giver, `up_to` as the
     tracker's tag, shape · setting · law · `contracts_text`), the lines (where a guild hall hands it out, T1076:
     `taken`, untoned; `group_text`, the site's
     `text` and `own_text`, `harm`, each toned by its own tone key), then the facts. SOLO, RISK, REP, PAY
     and MARKED always, "?" for a null key; NEEDS, GUILD (the rank the card's `guild` asks; its rep stands in REP), BLUEPRINTS, FACES, SYSTEMS and OFFERED only when not
     null. A kind of fact or of untoned line is one `data-group`, which leaves every card at once
     (PG-16); a toned line stays. With the eight fact keys all null, the card carries the fixed held
     line "?: solo, risk, rep, pay, marked", so that it never reads as all clear. */
  const FAM_FACTS = [   // [key, caption, level, lines, always]
    [["needs", "Needs", 6.1, 1, false], ["guild", "Guild", 6.1, 2, false], ["solo", "Solo", 6.2, 1, true], ["risk", "Risk", 6.5, 1, true], ["pay", "Pay", 6.0, 1, true]],
    [["rep", "Rep", 6.7, 2, true], ["blueprints", "Blueprints", 6.8, 1, false], ["marks", "Marked", 6.3, 1, true],
     ["encounter", "Faces", 6.4, 2, false]],
    [["systems", "Systems", 6.6, 1, false], ["offered", "Offered", 6.9, 2, false]]];
  const FAM_UNKNOWN = ["needs", "solo", "risk", "rep", "pay", "blueprints", "marks", "encounter"];
  const famFact = (c, k) => {           // a fact's text: the card's own key; the rank its guild asks, and the guild's rep beside the giver's (T1076)
    const g = cbObj(c.guild) || {};
    if (k === "guild") return cbStr(g.rank);
    return k === "rep" ? [c.rep, g.rep].filter(cbStr).join(", ") || null : cbStr(c[k]);
  };
  const FAM_LINES = [   // [the text, its tone key, icon, level, kind]
    [(c) => takenWords(c.taken, "hall"), "taken_tone", "flag", 5.2, "fam-l-taken"],   // where to take it: the last line to go
    [(c) => c.group_text, "group_tone", "dot", 5.5, "fam-l-group"],
    [(c) => (cbObj(c.site) ? c.site.text : null), "site_tone", "pin", 5.5, "fam-l-site"],
    [(c) => (cbObj(c.site) ? c.site.own_text : null), "site_own_tone", "walk", 5.4, "fam-l-own"],
    [(c) => c.harm, "harm_tone", "x", 5.3, "fam-l-harm"]];
  function famCard(c, first) {
    const lines = [];
    for (const [text, toneKey, ic, lvl, kind] of FAM_LINES) {
      const v = cbStr(text(c));
      if (!v) continue;
      const tone = c[toneKey];
      const n = cbLine(v, cbToned(tone) ? tone : null, ic);
      if (!cbToned(tone)) { n.dataset.group = kind; cut(n, lvl); }
      lines.push(n);
    }
    if (FAM_UNKNOWN.every((k) => c[k] === null || c[k] === undefined)) {
      lines.push(cbLine("?: solo, risk, rep, pay, marked", null, "dot", null, null, "cln--site"));
    }
    const cols = FAM_FACTS.map((col, ci) => {
      const facts = col.filter((f) => f[4] || famFact(c, f[0])).map(([k, label, lvl, n]) => {
        const fact = h("div", "ofact", h("dt", "", label), h("dd", "", t("span", "", famFact(c, k) || "?", n)));
        fact.dataset.group = "fam-" + k;
        if (k === "pay" && c.pay_from === "estimate") fact.dataset.est = "";
        return cut(fact, lvl);
      });
      return facts.length ? h("div", "ofacts__col" + (ci === 2 ? " ofacts__col--wide" : ""), facts) : null;
    });
    const what = [c.shape, c.setting, c.law, c.contracts_text].filter(cbStr).join(" · ");
    const card = h("div", "ore fam",
      h("div", "ore__head", t("h2", "ore__name", cbStr(c.giver) || ""), cbStr(c.up_to) ? h("span", "trk__tag fam__up", c.up_to) : null,
        what ? t("p", "ore__tier", what) : null),
      lines.length ? h("ul", "fam__lines", lines) : null,
      h("dl", "ofacts", cols));
    return first ? card : countRow(card, 2.9);
  }
  /* The cards block (no contract shown): "Picked contract families", the estimates' source once
     (`after_est_from`, after the fixed caption "est.:", only while a card's PAY estimate is in sight),
     the cards in the model's order (the cards after the first go at 2.9, the last first, counted with
     `after_more` on "+N more picked"). */
  function famsBlock(cards, more, est) {
    return B("fams", "act__hero fams frame", { cards: cards, more: more, est: est }, (d) => {
      const mo = moreLine("p", "fams__more", "below", d.more);
      mo.dataset.word = "picked";
      writeMoreOne(mo);
      return h("div", "",
        h("div", "fams__top", t("p", "ores__from", "Picked contract families"), d.est ? h("span", "asof", "est.: " + d.est) : null),
        h("div", "fams__cards", d.cards.map((c, i) => famCard(c, i === 0))),
        mo);
    });
  }
  // ---- end of Combat's records -------------------------------------------------------------------

  function vCombat(m, b) {
    // stage CB2 part A: the records beside a contract; the picked families' cards without one
    const brief = m.contract ? cbObj(m.brief) : null;
    const cards = m.contract ? [] : cbList(m.after);
    // stage CB2 part B2: with no contract and no card, the head's quiet way to the contract table (`s4`), only
    // while the payload has a `contracts` picks group and the contract catalog a revision (`s6`: none)
    const out = [headBlock("combat", m.where, b, undefined, !m.contract && !cards.length && ctCatalogNamed(b) ? "contracts" : null)];
    const tracked = trackedBlock(m);   // stage B5: the contract the game tracks, in a ship and on foot
    if (tracked) out.push(tracked);
    const est = cbStr(m.after_est_from) && cards.some((c) => c.pay_from === "estimate") ? m.after_est_from : null;
    const fams = cards.length ? famsBlock(cards, m.after_more, est) : null;
    if (m.on_foot) {
      // with the cards drawn, a `law` that draws no pane makes no block (an empty one took a gap: review
      // T489, fix round T499); without them a `law` object keeps main's "No contract" block
      const side = !!(m.ship_left || m.health || (fams ? lawShown(m.law) : m.law));
      if (fams) out.push(fams);
      if (m.contract || side) {
        out.push(B("main", "act__main act__main--foot", { contract: m.contract, ship_left: m.ship_left, law: m.law, health: m.health,
                                                         brief: brief, cards: !!fams }, (d) => {
          const row = h("div", "");
          if (d.contract) row.appendChild(cbColumn(cbCounted(contractCard(d.contract, "full", null, null, true)), d.brief));
          else if (!d.cards) row.appendChild(h("div", "empty", h("p", "empty__t", "No contract"), h("p", "empty__sub", "The log records no kills on foot.")));
          const ref = h("div", "act__ref frame");
          const recs = d.contract && d.brief ? cbRecords(d.brief) : null;   // the ref row's first pane, two columns wide
          if (recs) ref.appendChild(recs);
          if (d.health) ref.appendChild(h("div", "ref ref--health", cap("Health"), h("p", "ref__big ref__big--warn", icon("warn"), t("span", "", d.health, 2))));
          if (d.ship_left) {
            ref.appendChild(h("div", "ref ref--ship", cap("Your ship"), h("p", "ref__big", icon("ship"), t("span", "", d.ship_left.name || "Your ship")),
              t("p", "", [d.ship_left.where || "Left in the world", d.ship_left.when].filter(Boolean).join(" · "), 2)));
          }
          const lp = lawPane(d.law);
          if (lp) ref.appendChild(cut(lp, 4));
          if (ref.childNodes.length) row.appendChild(ref);
          return row;
        }));
      }
      return out;
    }
    // With a contract its objective leads (the largest type on the view), and the session's tally
    // follows it in smaller figures; without one the tally is the view's hero, but under the picked
    // families' cards, which stand above it as a contract does.
    // (`contractLeads`, not `lead`: that name is the builder lead(), plan T390 stage W2)
    const contractLeads = !!m.contract;
    const minor = contractLeads || !!fams;
    const tallyAt = out.length;
    if (fams) out.push(fams);
    if (m.tally || m.ship) {
      out.push(B("hero", "act__hero figs tally frame" + (minor ? " tally--minor" : ""), { ship: m.ship, tally: m.tally, downed: m.downed, minor: minor }, (d) => {
        const n = h("div", "");
        if (d.downed) cut(n, 3);           // downed: the contract matters more than the tally
        else if (d.minor) cut(n, 4);       // under a contract or the cards: a crowded view drops the tally before the controls
        const tl = d.tally || {};
        if (d.ship && !d.downed) {
          n.appendChild(h("div", "fig fig--ship", cap("Ship"), lead("p", "fig__name", d.ship.name, "cell", 2), d.ship.note ? t("p", "fig__sub", d.ship.note, 2) : null));
        }
        if (d.tally) {
          const crip = tl.crippled > 0 ? " · " + tl.crippled + " crippled" : "";
          n.appendChild(fig("Destroyed", String(tl.destroyed || 0), null, "ships this session" + crip));   // `kills_verified` not drawn (T221)
          n.appendChild(fig("Lost", String(tl.lost || 0), null, "ships", { cls: tl.lost > 0 ? "fig--bad" : "" }));
          n.appendChild(fig("Downed", String(tl.downed || 0), null, "times", { cls: tl.downed > 0 ? "fig--bad" : "" }));
        }
        const x = cbTallyRows(d.ship, d.tally, d.downed);
        if (x) n.appendChild(x);
        return n;
      }));
    }
    // "Downed" and "Dead" are the red alert's already
    if (m.health && !(m.downed && /^(Downed|Dead)$/.test(m.health))) {
      out.splice(tallyAt, 0, B("health", "act__next act__next--warn", m.health, (d) => healthLine(d)));
    }
    const lp = lawShown(m.law);
    const mainAt = out.length - (m.tally || m.ship ? 1 : 0);   // just before the tally
    if (m.contract || lp) {
      const main = B("main", "act__main" + (contractLeads ? " combat__lead" : ""), { contract: m.contract, law: m.law, brief: brief }, (d) => {
        const row = h("div", "");
        if (d.contract) row.appendChild(cbColumn(cbCounted(contractCard(d.contract, "normal", null, null, true)), d.brief));
        const law = lawPane(d.law);
        const recs = d.contract && d.brief ? cbRecords(d.brief) : null;
        if (recs) {
          // the side column: the records pane over the law pane, each giving way on its own (the row takes
          // one column when both are gone: style.css, `.v--combat .act__main`)
          const side = h("div", "act__ref frame", recs);
          if (law) side.appendChild(cut(law, 4));
          row.appendChild(side);
        } else if (law) {
          row.appendChild(cut(h("div", "act__ref frame", law), 4));
        }
        return contractLeads ? row : cut(row, 2);
      });
      if (contractLeads) out.splice(mainAt, 0, main);
      else out.push(main);
    }
    if (!m.downed) out.push(m.controls ? controlsBlock(m.controls, 3) : handsHere(3));
    return out;
  }

  // ---- Cargo's manifest and record (stage CG2 part A1) ------------------------------
  /* What Cargo draws of stage CG1a's keys (DECISIONS
     VW-41, PG-19; rulings U98 to U104, U115). Every word is the model's but the design's captions ("Still
     to deliver", "In all", "Stops by place", "Pick up", "Drop off", "Contract", "you are here", "at least",
     "SCU"). The manifest (`manifest`, from one contract on) stands in the side pane beside the contract
     card, in the place of the card's stop list, with the record (`brief`) under it; the hero draws Still
     to deliver (`manifest.left`, `manifest.total` under it) and the manifest's own grid (U98) where the
     built "Contract" and grid figures stood. A stop's look is its `state` word alone ("now", "open",
     "done", "failed"; any other word as "open"); the grid's answer is toned exactly when its `tone` is
     "warn". What gives way (`data-cut`): the record's orders 6.6, the last first, counted; its line 6.5;
     done and failed stops 6.4, the last first, counted on the manifest's "+N more" with `manifest.more`;
     the notes 6.3; open stops 2.4, counted; the card's title 1.9 (Cargo only). Never: the hero, the stop
     under way, "Pickup: ?", a place's name while one of its stops is drawn (the stylesheet hides a place
     whose stops all gave way). A model without these keys (a service from before stage CG1a) draws Cargo
     as it was. */
  const CG_MARK = new Map([["now", "now"], ["open", "dot"], ["done", "check"], ["failed", "x"]]);
  // one line of the manifest or the record: an icon and the model's words on `lines` lines at most, the whole in its title
  function cgLine(text, ic, lines, extra) {
    const body = h("span", "cln__t clamp" + (lines || 1), text);
    body.title = text;
    return h("li", "cln" + (extra ? " " + extra : ""), icon(ic), body);
  }
  /* Still to deliver: `left.scu` large with the unit, "at least" before it on the figure's own line
     exactly when `left.at_least` is true (never read from a text); `left.text` whole and alone where
     `left.scu` is null; "In all" and `total.text` under it. Absent with `left` null. */
  function cgLeftFig(left, total) {
    const l = cbObj(left);
    if (!l) return null;
    const tt = cbObj(total);
    const scu = cbStr(l.scu);
    const line = scu
      ? h("p", "fig__line fig__line--al", l.at_least === true ? h("span", "fig__al", "at least") : null,
          h("span", "fig__nu", h("b", "fig__num num", scu), h("span", "fig__unit", "SCU")))
      : h("p", "fig__line", h("b", "fig__num num", cbStr(l.text) || ""));
    let sub = null;
    if (tt && cbStr(tt.text)) {
      sub = h("p", "fig__sub clamp2", h("span", "cap fig__k", "In all"), tt.text);
      sub.title = "In all " + tt.text;
    }
    return h("div", "fig fig--left", h("h2", "cap", "Still to deliver"), line, sub);
  }
  // the manifest's grid: the built figure; its answer the records' toned line inside it exactly when `tone` is "warn"
  function cgGridFig(grid) {
    const g = cbObj(grid);
    if (!g) return null;
    const warn = g.tone === "warn" && !!cbStr(g.sub);
    const n = fig(cbStr(g.title) || "Cargo grid", g.big, g.unit, warn ? null : g.sub, { cls: "fig--grid" });
    if (warn) {
      const body = h("span", "cln__t clamp2", g.sub);
      body.title = g.sub;
      n.appendChild(h("p", "fig__sub fig__sub--warn cln cln--warn", icon("warn"), body));
    }
    return n;
  }
  /* A stop (the built `.stop` row in three columns): the mark; the words (`what`, clamped to a line,
     with `scu` set; else `text` whole on up to two lines; neither: the kind line alone) and under them
     the kind line, "Pick up" or "Drop off" and, from two contracts, the contract tag; the figure,
     `done` "/" `scu` for a drop-off with `done`, else `scu`, and "SCU", never cut. */
  function cgStop(s, tag) {
    const st = CG_MARK.has(s.state) ? s.state : "open";
    const scu = cbStr(s.scu);
    let words = null, figure = null;
    if (scu) {
      if (cbStr(s.what)) words = t("b", "stop__place", s.what, 1);
      const n = s.kind === "dropoff" && cbStr(s.done) ? s.done + "/" + scu : scu;
      figure = h("span", "stop__scu num", n, h("small", "", " SCU"));
    } else if (cbStr(s.text)) {
      words = t("b", "stop__place", s.text, 2);
    }
    const k = h("span", "cman__k", h("span", "stop__kind", s.kind === "pickup" ? "Pick up" : "Drop off"),
                tag ? h("span", "cman__c", "Contract " + s.contract) : null);
    const li = h("li", "stop cman__stop cman__stop--" + st, h("span", "obj__n", icon(CG_MARK.get(st))), h("span", "stop__what", words, k), figure);
    return st === "now" ? li : countRow(li, st === "open" ? 2.4 : 6.4);
  }
  /* The manifest: "Pickup: ?" (`pickup.text`) first, the places in the model's order (a null `place`
     reads "?"; "you are here" exactly when `here`), each with its stops; "+N more" (the model's `more`
     and the stops not drawn); the notes as sent, but the `no_pickup` line while `pickup` stands and one
     contract is held (it would say "Pickup: ?" twice). */
  function cgManifest(man, pickup) {
    const tag = num(man.contracts) && man.contracts > 1;
    const pk = cbObj(pickup) && cbStr(pickup.text) ? pickup.text : null;
    const places = cbList(man.places).map((p) => h("li", "cman__place" + (p.here === true ? " cman__place--here" : ""),
      h("p", "cman__p", icon("pin"), cbStr(p.place) ? t("b", "cman__name", p.place, 1) : h("b", "cman__name cman__name--q", "?"),
        p.here === true ? h("span", "cap cman__here", "you are here") : null),
      h("ol", "stops cman__stops", cbList(p.stops).map((s) => cgStop(s, tag)))));
    const more = moreLine("p", "cman__more", "below", man.more);
    more.dataset.word = "";                    // the design's form: "+4 more"
    writeMoreOne(more);
    const notes = cbList(man.notes).filter((x) => cbStr(x.text) && !(x.kind === "no_pickup" && pk && man.contracts === 1));
    return h("section", "ref cman", cap("Stops by place"), pk ? cgLine(pk, "pin", 1, "cman__pickup") : null,
             h("ol", "cman__places", places), more,
             notes.length ? h("ul", "cman__notes", notes.map((x) => cut(cgLine(x.text, "dot", 2), 6.3))) : null);
  }
  /* The record (`brief`): its caption, its line (6.5), then one line for each order (`what`, `text`, and
     " · " `box`, a null part left out; 6.6, the last first, counted with `orders_more`). `lines` and
     `orders_line` are not drawn. Null with no line and no order. */
  function cgRecord(br) {
    const b = cbObj(br);
    if (!b) return null;
    const L = [];
    if (cbStr(b.line)) L.push(cut(cgLine(b.line, "doc", 2), 6.5));
    for (const o of cbList(b.orders)) {
      const what = [cbStr(o.what), cbStr(o.text)].filter(Boolean).join(" ");
      const text = [what || null, cbStr(o.box)].filter(Boolean).join(" · ");
      if (text) L.push(countRow(cgLine(text, "box", 1), 6.6));
    }
    if (!L.length) return null;
    const more = moreLine("p", "cbr__more", "below", b.orders_more);
    more.dataset.word = "";
    writeMoreOne(more);
    return h("section", "ref cbr cg-rec", cap(cbStr(b.caption) || ""), h("ul", "cbr__list", L), more);
  }
  // ---- end of Cargo's manifest and record --------------------------------------------------------------

  /* Cargo with trade (stage CG2 part A2;
     DECISIONS VW-41 and PG-17 as widened; rulings U106 to U108). What CG1b's model sends: `goods`, the
     picked goods as cards (one to three full cards, four to six half cards: CG_HALF) under the line
     `goods_line`, with `goods_from` once at its right and the switch while `picks.goods.can_switch`; with
     no card and the switch, the switch alone; `buy_here` (what the terminal here sells that pays more
     elsewhere); `trades` (the session's buys and sales, their sums, the open buys, the last session's).
     Every word but the captions is the model's; a margin is muted exactly when `margin.value` is below 0
     (a look by a number the model sends, not a tone); "est." is the model's, in the plain look. The labels
     BUY AT, SELL AT, BUY HERE and SELL HERE are the user's side. A dated price keeps its figure, its day
     and the "here" mark whole: only the place after them is shortened (datedLine). What gives way
     (`data-cut`), with no haul: buy-here rows past the third 6.8 and the trades' rows past the third 6.0,
     counted; on every card at once (one kind, `data-group`) BUY HERE and SELL HERE 5.9, the estimate 5.7
     (a buy-here row's too), BUY AT 5.6, SELL AT 5.5; the cards after the first 2.9, the last first,
     counted on "+N more picked". Under a haul (D4: the haul wins, the trade goes before the controls): the
     same rows and kinds, the cards after the first 4.6, the cards block (or buy-here, or the switch
     alone) 4.5, the trades 4.4. Never: the line over the cards, the first card's name and margin. A model
     without these keys (a service from before stage CG1b) draws none of them. */
  const CG_HALF = 4;
  const cgGoodsOf = (m) => cbList(m.goods).filter((g) => cbStr(g.key));                          // the cards drawn
  const cgBuyHereOf = (m) => (cbObj(m.buy_here) && cbList(m.buy_here.rows).length ? m.buy_here : null);   // buy-here drawn
  const cgPriceOk = (p) => (cbObj(p) && cbStr(p.price) ? p : null);
  // a dated price: the figure, its day, "here" when `here`, then "at" the place and its system (the place last)
  function cgPrice(p, place, cls) {
    const at = place && cbStr(p.at) ? p.at + (cbStr(p.system) ? ", " + p.system : "") : null;
    return datedLine("span", cls || "gc__p", [h("b", "num", p.price), cbStr(p.date) ? [" ", fdate(p.date)] : null,
                                              place && p.here === true ? [" ", h("span", "cap gc__here", "here")] : null], at);
  }
  function cgKind(node, group, level) {         // a kind of line: dropped and put back on every card at once
    node.dataset.group = group;
    return cut(node, level);
  }
  // a goods card: the name, the margin at the head's right, `for_ship` whole, then BUY AT, SELL AT, BUY HERE, SELL HERE
  function cgCard(g, first, half, level) {
    const fact = (group, lv, label, p, place) => cgKind(h("div", "ofact", h("dt", "", label), h("dd", "", cgPrice(p, place))), group, lv);
    const ah = cbObj(g.at_here) || {};
    const rows = [cgPriceOk(g.buy) ? fact("cg-buy", 5.6, "Buy at", g.buy, true) : null,
                  cgPriceOk(g.sell) ? fact("cg-sell", 5.5, "Sell at", g.sell, true) : null,
                  cgPriceOk(ah.buy) ? fact("cg-here", 5.9, "Buy here", ah.buy, false) : null,
                  cgPriceOk(ah.sell) ? fact("cg-here", 5.9, "Sell here", ah.sell, false) : null].filter(Boolean);
    const mg = cbObj(g.margin) && cbStr(g.margin.text) ? g.margin : null;
    const card = h("div", "ore gcard" + (half ? " ore--half" : ""),
      h("div", "ore__head", t("h2", "ore__name", g.key, 1),
        mg ? h("span", "gc__m num" + (num(mg.value) && mg.value < 0 ? " gc__m--neg" : ""), mg.text) : null),
      cbStr(g.for_ship) ? cgKind(h("p", "gc__est", g.for_ship), "cg-est", 5.7) : null,
      rows.length ? h("dl", "ofacts gc__facts", rows) : null);
    return first ? card : countRow(card, level, g.key);
  }
  // the switch between the plan's trade and the picks: "Show my picks" while the plan shows, "Show the plan" while the picks do
  function cgSwitchOf(b) {
    const pk = picksOf(b);
    return cgSwitchFor(pk ? cbObj(pk.goods) : null);
  }
  function cgSwitchFor(g) {                     // the goods group's switch, on Cargo and in "Picked" (part B2)
    if (!g || g.can_switch !== true) return null;
    return g.showing === "plan" ? { show: "picks", text: "Show my picks" }
      : g.showing === "picks" ? { show: "plan", text: "Show the plan" } : null;
  }
  // one click sends the change; the label and the cards change only when a message carries it
  function cgSwitch(sw) {
    const btn = h("button", "pick swl", icon("live"), t("span", "pick__t", sw.text));
    btn.type = "button";
    btn.addEventListener("click", (e) => change("/api/picks/group/show", { group: "goods", show: sw.show }, btn, "The view", null, e));
    return btn;
  }
  function cgMore(cls, base, word) {           // "+N more" in the design's form ("+2 more picked")
    const n = moreLine("p", cls, "below", base);
    n.dataset.word = word;
    writeMoreOne(n);
    return n;
  }
  // the cards (or the switch alone) and buy-here, in the view's order
  function cgTradeBlocks(m, b, haul) {
    const out = [];
    const goods = cgGoodsOf(m);
    const sw = cgSwitchOf(b);
    if (goods.length) {
      out.push(B("cards", "act__hero gcards frame", { goods: goods, line: cbStr(m.goods_line), from: cbStr(m.goods_from), sw: sw, haul: haul }, (d) => {
        const half = d.goods.length >= CG_HALF;
        const n = h("div", "", h("div", "fams__top ores__top", d.line ? t("p", "ores__from", d.line) : null,
                                 d.from ? t("span", "asof", d.from) : null, d.sw ? cgSwitch(d.sw) : null),
          h("div", "gcards__cards" + (half ? " gcards--half" : ""), d.goods.map((g, i) => cgCard(g, i === 0, half, d.haul ? 4.6 : 2.9))),
          cgMore("fams__more", 0, "picked"));
        return d.haul ? cut(n, 4.5) : n;
      }));
    } else if (sw) {
      out.push(B("sw", "cg-sw", { sw: sw, haul: haul }, (d) => {
        const n = h("div", "", cgSwitch(d.sw));
        return d.haul ? cut(n, 4.5) : n;
      }));
    }
    const bh = cgBuyHereOf(m);
    if (bh) {
      out.push(B("buyhere", "selltab frame cg-bh", { bh: bh, haul: haul, way: gtCatalogNamed(b) }, (d) => {
        const n = cgBuyHere(d.bh, d.way);
        return d.haul ? cut(n, 4.5) : n;
      }));
    }
    return out;
  }
  // buy-here: what the terminal here sells, its price and day, where it sells best (the place last), the margin (a text here);
  // its head carries the quiet way to the goods table (`way`; stage CG2 part B2)
  function cgBuyHere(bh, way) {
    const rows = cbList(bh.rows).map((r, i) => {
      const s = cgPriceOk(r.sell);
      const row = h("div", "sr bhr",
        h("span", "sr__what", t("b", "", r.what, 1), cbStr(r.for_ship) ? cgKind(h("span", "gtr__est", r.for_ship), "cg-est", 5.7) : null),
        h("span", "sr__here", cbStr(r.buy) ? h("span", "sr__price num", r.buy) : null, fdate(cbStr(r.date))),
        s ? cgPrice(Object.assign({}, s, { here: false }), true, "sr__best") : h("span", "sr__best"),
        h("span", "sr__n num gc__m", cbStr(r.margin) || ""));
      return i >= 3 ? countRow(row, 6.8, cbStr(r.what) || "") : row;
    });
    return h("div", "", h("h2", "sr__from", h("span", "cap", "Sold here, pays more elsewhere"), cbStr(bh.from) ? t("span", "asof", bh.from) : null,
                          way ? pkButton("pbtn--sm pbtn--quiet", "find", "Goods table", gtFromView) : null),
             h("div", "sr bhr bhr--head", h("span", "cap", "What"), h("span", "cap sr__n", "Buy here"), h("span", "cap", "Sell at"),
               h("span", "cap sr__n", "Margin")),
             rows, cgMore("fams__more", bh.more, ""));
  }
  const cgTradesOf = (tr) => {
    const x = cbObj(tr);
    return x && (cbList(x.rows).length || cbList(x.open).length || (cbObj(x.last_session) && cbStr(x.last_session.text))) ? x : null;
  };
  // the session's trades: a row is did, what, the quantity, the amount, the place, the time; the sums; the open buys; the last session's.
  // Under a haul the block gives way whole at 4.4. With no haul and the desk or a pinned run drawn (`desk`; T958, the user's
  // drop order of Dec 17) rows 1 to 3 (counted on the "+N more") and the open-buys and last-session lines give way at
  // TR_ROWS_AT, leaving the caption, the "+N more" and the sums line, and the block whole at TR_AT; with neither, nothing
  // gives way here but the rows past the 3rd (R-G7: Cargo's own levels do not move)
  const TR_ROWS_AT = 2.6, TR_AT = 2.4;
  function cgTrades(tr, haul, desk) {
    const beside = !haul && !!desk;
    const rows = cbList(tr.rows).map((r, i) => {
      const q = cbStr(r.scu) ? r.scu + " SCU" : cbStr(r.logged) || "";
      const li = h("li", "trow2", h("span", "trow2__did cap", cbStr(r.did) || ""), t("b", "trow2__what", r.what, 1), h("span", "trow2__q num", q),
                   h("span", "trow2__amt num", cbStr(r.amount) || ""), cbStr(r.at) ? t("span", "trow2__at", r.at, 1) : h("span", "trow2__at"),
                   h("span", "trow2__t num", cbStr(r.text) || ""));
      return i >= 3 ? countRow(li, 6.0, cbStr(r.what) || "") : beside ? countRow(li, TR_ROWS_AT, cbStr(r.what) || "") : li;
    });
    const sums = [["Spent", tr.spent, ""], ["Earned", tr.earned, ""], ["Net", tr.net, " tsum__net"]].filter((x) => cbStr(x[1]));
    const open = cbList(tr.open).map((o) => [cbStr(o.what), cbStr(o.text)].filter(Boolean).join(": ")).filter(Boolean);
    const ls = cbObj(tr.last_session) && cbStr(tr.last_session.text) ? tr.last_session.text : null;
    const n = h("div", "", h("h2", "hblk__h", h("span", "cap", "Trades this session"), h("span", "asof", "as logged")),
      rows.length ? [h("ol", "trows2", rows), cgMore("fams__more", tr.more, "")] : null,
      sums.length ? h("p", "tsum", sums.map(([k, v, c]) => h("span", "tsum__i", h("span", "cap", k), h("b", "num" + c, v)))) : null,
      open.length || ls ? tdCut(h("ul", "cg-open", open.map((x) => cgLine(x, "coin", 1)), ls ? cgLine(ls, "clock", 2) : null), beside ? TR_ROWS_AT : null) : null);
    return haul ? cut(n, 4.4) : beside ? cut(n, TR_AT) : n;
  }
  // ---- end of Cargo with trade --------------------------------------------------------------------------

  // ---- the trade desk and the pinned run (plan T943 stage TD4) ----------------------------------------
  /* What Cargo draws of the trade desk's keys (plan T943 R-M1 to R-M5, design A "stacked" by T948, rulings G1 to
     G10; the page's requirements R-G1 to R-G12): the pinned run (`run`, block key "run") and the desk (`desk`, key
     "desk"), in that order. With no haul they stand after the head, the lead or hero and the "At a stop" keys line,
     before the goods cards, buy-here, the trade pane, the trades and the controls; under a haul (`contract` or
     `manifest`, as vCargo has it: G8; a trade pane alone is no haul) after the contract row (`main`), before the
     trade blocks. Cargo's empty block is left out while either is drawn (G5). Every text is a key's value, set as
     text and as a text node of its own; the page's only words are R-G4's captions, and an unknown value is "?". No
     sentence is ever read: a note's look is `note_tone` (amber with the warning icon exactly when "warn") and
     `note_kind` (the find icon for "never", else the dot), a row's its `check.tone`, a step's its `state` word;
     `mismatch`, `best_note` and a run's `changed` are always warning lines; the asked line is in its old look with
     "old answer" exactly when `asked.stale` is true. With `state` other than "ok" the desk draws its head (the asked
     line, the button, the `for` line and the note) and nothing else (R-G6). The button posts `POST /api/trade/ask`
     with {} and is disabled exactly when `can_ask` is false or `busy` is set (then it reads "Asking"); an answer
     with `started` false shows TD_STARTED in the toast. A pin posts `POST /api/trade/pin` with {"key": <the row's
     key>}, a pinned row's pin and Unpin {"key": null}; each through change(), once a press. Nothing runs by itself.
     What gives way is TD_LV (R-G7), no haul / under a haul, and TD_SUB_AT, TD_HOW_AT, TD_FOR_AT in both; each row
     that gave way is counted on its list's "+N more" with the model's `more`. T958's drop order (the user's, Dec 17)
     added, with no haul, the first "More routes" row (`rows1`, 2.5) and that list whole (`more`, 2.45), and with the
     desk or a run drawn the trades' TR_ROWS_AT and TR_AT (cgTrades); under a haul the run's "Pinned <when> · <source>"
     and its Unpin button (`runWhen`, 2.42) and its head line whole (`runHead`, 2.41). Never: with no haul the desk's head
     and its button, and the best route while nothing is pinned; anywhere the run's "now" step and `changed`. A
     model without `desk` and `run`, or with both null, draws Cargo as before (R-G1). Plan T964 adds `desk.hold`, the
     block "To sell", after the head (tdHold, TD_HOLD_LV); a model without it draws the desk as before (H-M6). */
  const TD_LV = Object.freeze({
    free: Object.freeze({ own2: 7.9, own: 7.8, mk4: 7.6, rows4: 7.4, mk2: 5.3, rows2: 5.25, market: 5.2, best: null, bestPinned: 3.4,
                          desk: null, done: 3.9, title: null, sum: 2.2, open: 1.8,
                          rows1: 2.5, more: 2.45, runWhen: null, runHead: null }),
    haul: Object.freeze({ own2: 7.9, own: 7.8, mk4: 7.6, rows4: 7.4, mk2: 4.85, rows2: 4.75, market: 4.8, best: 4.3, bestPinned: 4.3,
                          desk: 4.25, done: 4.2, title: 2.6, sum: 2.55, open: 2.45,
                          rows1: null, more: null, runWhen: 2.42, runHead: 2.41 }),
  });
  const TD_SUB_AT = 2.8, TD_HOW_AT = 2.75, TD_FOR_AT = 2.7;     // the source's sub-line, the best's `net_how`, the `for` line
  const TD_STARTED = "Asked a moment ago: this answer stands";   // the toast for an answer with `started` false (R-G2)
  const TD_STEP = new Map([["now", "now"], ["open", "later"], ["done", "check"]]);   // a step's `state` -> its icon (another word: "open")
  const tdQ = (x) => (typeof x === "string" && x ? x : "?");     // a model's text, or "?" in its place
  const tdCap = (text, cls) => h("span", "cap" + (cls ? " " + cls : ""), text);
  function tdCut(node, n) { return node && n !== null && n !== undefined ? cut(node, n) : node; }
  function tdTitled(node, text) { if (typeof text === "string" && text) node.title = text; return node; }
  // a note or a warning line in the built .cln look, on two lines at most, the whole in its title
  function tdLine(text, warn, ic) {
    return h("p", "cln" + (warn ? " cln--warn" : ""), icon(warn ? "warn" : ic || "dot"), t("span", "cln__t", text, 2));
  }
  // the check: the boxed warning tag (the verdict word and `detail`) exactly when `tone` is "warn"; "ok" the check mark
  function tdCheck(c) {
    const k = cbObj(c);
    if (!k) return null;
    if (k.tone === "warn") return h("span", "tdck tdck--warn", icon("warn"), tdQ(k.verdict), cbStr(k.detail) ? h("span", "tdck__d", k.detail) : null);
    if (k.verdict === "ok") return h("span", "tdck", icon("check"), "ok");
    return h("span", "tdck", tdQ(k.verdict));
  }
  // one end of a route: the place and system may end in an ellipsis (whole in the title); price, age and source never shrink
  function tdEnd(word, e) {
    const x = cbObj(e);
    if (!x) return h("div", "tde", h("span", "tde__w", word), h("span", "tde__at", "?"),
      h("span", "tde__keep", h("b", "tde__p num", "?"), h("span", "tde__age num", "?"), h("span", "tde__src", "?")));
    return h("div", "tde", h("span", "tde__w", word), tdTitled(h("span", "tde__at", tdQ(x.place)), x.place),
      h("span", "tde__sys", "· ", tdQ(x.system)), x.here === true ? h("span", "gc__here", "here") : null,
      h("span", "tde__keep", h("b", "tde__p num", tdQ(x.price)), h("span", "tde__age num", tdQ(x.age)), h("span", "tde__src", tdQ(x.src))));
  }
  // a row's pin: "Pinned" on a pinned row, whose press unpins ({"key": null}); a row with no key cannot be pinned
  function tdPin(r, big) {
    const on = r.pinned === true;
    const key = cbStr(r.key);
    const b = h("button", "pbtn" + (big ? "" : " pbtn--sm pbtn--quiet tdpin"), icon("pin"), on ? "Pinned" : big ? "Pin this run" : "Pin");
    b.type = "button";
    b.dataset.td = "pin";
    b.setAttribute("aria-pressed", on ? "true" : "false");
    if (!on && !key) b.disabled = true;
    b.addEventListener("click", (e) => change("/api/trade/pin", { key: on ? null : key }, e.currentTarget, "The pin", null, e));
    return b;
  }
  // a row's meta line: cost (and "over balance" exactly where `over_balance` is true), an hour, minutes, start, jump,
  // the check's notes (an own row's `flags`)
  function tdMeta(r, cls) {
    const ck = cbObj(r.check);
    const notes = (ck ? (Array.isArray(ck.notes) ? ck.notes : []) : Array.isArray(r.flags) ? r.flags : []).filter((x) => cbStr(x));
    const over = r.over_balance === true;
    return h("div", cls,
      cbStr(r.cost) || over ? h("span", over ? "tdr__over" : "", "cost ", h("span", "num", tdQ(r.cost)), over ? [" ", icon("warn"), " over balance"] : null) : null,
      cbStr(r.fee) ? h("span", "", r.fee) : null,        // T1079: the loading fee, est., beside the net and never in it
      cbStr(r.per_hour) ? h("span", "", h("b", "num", r.per_hour), " an hour") : null,
      h("span", "", tdQ(r.minutes)),
      h("span", "", "start ", h("b", "num", tdQ(r.start))),
      r.jump === true ? h("span", "", icon("jump"), " jump") : null,
      notes.length ? h("span", "tdr__notes", notes.map((x) => h("span", "", x))) : null);
  }
  function tdEnds(r, cls) {                  // the two ends, or a circuit's legs, each with its two ends (R-G6)
    const legs = cbList(r.legs);
    if (!legs.length) return [tdEnd("Buy", r.buy), cls ? icon("later", cls) : null, tdEnd("Sell", r.sell)];
    return legs.map((g) => [h("div", "tdr__leg", h("b", "", tdQ(g.commodity)), h("span", "", tdQ(g.load))),
                            cls ? h("div", "tdr__ends", tdEnd("Buy", g.buy), icon("later", cls), tdEnd("Sell", g.sell)) : [tdEnd("Buy", g.buy), tdEnd("Sell", g.sell)]]);
  }
  // a route row (more routes, the reader's own): rank, commodity and load, net, the check and a small pin, the ends,
  // the meta line; `at` its level (null: it never gives way), counted on its list's "+N more"
  function tdRow(r, at) {
    const ck = cbObj(r.check);
    const legs = cbList(r.legs);
    const n = h("div", "tdr" + (ck && ck.tone === "warn" ? " tdr--warn" : "") + (r.pinned === true ? " tdr--pinned" : ""),
      h("span", "tdr__n num", "#", num(r.rank) ? String(r.rank) : "?"),
      h("div", "tdr__what", tdTitled(h("span", "tdr__c", tdQ(r.commodity)), r.commodity), h("span", "tdr__load", tdQ(r.load))),
      h("div", "tdr__money", h("b", "tdr__net num", tdQ(r.net)), h("span", "tdr__u", "net")),
      h("div", "tdr__act", tdCheck(ck), tdPin(r, false)),
      legs.length ? tdEnds(r, "tdr__arrow") : h("div", "tdr__ends", tdEnds(r, "tdr__arrow")),
      tdMeta(r, "tdr__meta"));
    return at === null || at === undefined ? n : countRow(n, at);
  }
  // the best route: its caption and check, the commodity large, the net the largest figure with "Pin this run" under it;
  // `held`: the hold has a group, and the caption line says "for an empty hold" (plan T964 H-G3)
  function tdBest(r, note, at, own, held) {
    const ck = cbObj(r.check);
    const over = r.over_balance === true;
    return tdCut(h("div", "tdb" + (ck && ck.tone === "warn" ? " tdb--warn" : ""),
      h("div", "tdb__k", tdCap(own ? "Best by the reader" : "Best route"), held ? h("span", "tdb__empty", "for an empty hold") : null, tdCheck(ck) || h("span", "tdck tdck--none", "no check")),
      cbStr(note) ? h("div", "tdb__k", tdLine(note, true)) : null,
      h("div", "tdb__what", tdTitled(h("div", "tdb__c", tdQ(r.commodity)), r.commodity),
        h("div", "tdb__load", tdQ(r.load), cbStr(r.cost) || over ? [" · cost ", h("span", "num", tdQ(r.cost))] : null,
          over ? h("span", "tdr__over", " ", icon("warn"), " over balance") : null)),
      h("div", "tdb__money", h("div", "tdb__net", h("b", "num", tdQ(r.net)), tdCap("net")),
        cbStr(r.net_how) ? cut(h("div", "tdb__how", r.net_how), TD_HOW_AT) : null, tdPin(r, true)),
      h("div", "tdb__ends", tdEnds(r, null)),
      tdMeta(r, "tdb__meta")), at);
  }
  // the head: the coin, "Trade desk", when it was asked (or "Asking since"), the button; the `for` line; with an answer
  // the source line and `mismatch`; the note
  function tdHead(d, ok) {
    const f = cbObj(d.for) || {};
    const busy = d.busy !== null && d.busy !== undefined;
    const bz = cbObj(d.busy) || {}, asked = cbObj(d.asked);
    const old = !!asked && asked.stale === true;
    const when = busy ? h("span", "tdh__asked tdh__asked--busy", icon("clock"), tdQ(bz.text), " since ", tdQ(bz.when))
      : asked ? h("span", "tdh__asked" + (old ? " tdh__asked--old" : ""), icon("clock"), tdQ(asked.text), " · ", tdQ(asked.age),
                  old ? [" · ", tdCap("old answer")] : null)
      : null;
    const btn = h("button", "pbtn tdh__btn", icon("find"), busy ? "Asking" : tdQ(d.ask_word));
    btn.type = "button";
    btn.dataset.td = "ask";
    btn.disabled = d.can_ask === false || busy;
    btn.addEventListener("click", (e) => change("/api/trade/ask", {}, e.currentTarget, "The trade desk",
      (a) => { if (a && a.started === false) toast(TD_STARTED); }, e));
    const from = cbStr(f.from) ? [h("b", "", f.from), cbStr(f.from_how) ? [" (", f.from_how, ")"] : null] : h("b", "q", "?");
    const forLine = cut(h("p", "tdh__for clamp2", "For ", h("b", "", tdQ(f.ship)), cbStr(f.ship_how) ? [" (", f.ship_how, ")"] : null,
      " · ", h("b", "", tdQ(f.hold)), " · from ", from, " · budget ", h("b", "num", tdQ(f.budget)),
      cbStr(f.budget_read) ? [" (", f.budget_read, ")"] : null, cbStr(f.rule) ? [" · ", f.rule] : null), TD_FOR_AT);
    const src = ok ? cbObj(d.source) : null;
    const lines = h("div", "tdh__lines",
      ok && cbStr(d.mismatch) ? tdLine(d.mismatch, true) : null,
      cbStr(d.note) ? tdLine(d.note, d.note_tone === "warn", d.note_kind === "never" ? "find" : "dot") : null);
    return h("div", "tdh", h("div", "tdh__k", icon("coin"), tdCap("Trade desk"), when), btn, forLine,
      src ? h("p", "tdh__src", h("b", "", tdQ(src.text)), cbStr(src.sub) ? cut(h("span", "", src.sub), TD_SUB_AT) : null) : null, lines);
  }
  function tdList(head, sub, rows, more) {   // a list under a hairline: its caption, its sub-line, the rows, "+N more"
    const list = h("div", "tdl", rows, cgMore("td-more", num(more) ? more : 0, ""));
    list.dataset.moreScope = "";
    return h("div", "tdlist", h("div", "tdlist__h", tdCap(head), cbStr(sub) ? tdTitled(h("span", "tdlist__sub", sub), sub) : null), list);
  }
  function tdMore(d, lv) {                   // the routes after the best, in the answer's order, the rank shown
    const rows = cbList(d.rows);
    if (!rows.length && !(num(d.more) && d.more > 0)) return null;
    const own = !!cbObj(d.source) && d.source.kind === "own";
    return tdCut(tdList(own ? "More by the reader" : "More routes", own ? "the reader's order" : "CargoDeck's order",
      rows.map((r, i) => tdRow(r, i === 0 ? lv.rows1 : i < 3 ? lv.rows2 : lv.rows4)), d.more), lv.more);
  }
  function tdMarket(d, lv) {                 // one line a row, up or down by `dir`; null: its caption and "?"
    const m = cbObj(d.market);
    if (!m) return h("div", "tdlist", h("div", "tdlist__h", tdCap("Market")), h("p", "tdm__q", "?"));
    const rows = cbList(m.rows);
    if (!rows.length) return h("div", "tdlist", h("div", "tdlist__h", tdCap("Market"), cbStr(m.sub) ? h("span", "tdlist__sub", m.sub) : null),
                               h("p", "tdm__empty", tdQ(m.empty)));
    return tdList("Market", m.sub, rows.map((x, i) => {
      const dir = x.dir === "up" || x.dir === "down" ? x.dir : null;
      const flags = (Array.isArray(x.flags) ? x.flags : []).filter((y) => cbStr(y));
      const n = h("div", "tdm",
        tdTitled(h("span", "tdm__c", tdQ(x.commodity)), x.commodity), h("span", "tdm__p num", tdQ(x.price)),
        h("span", "tdm__ch" + (dir ? " tdm__ch--" + dir : ""), dir ? h("span", "tdm__dir") : null, h("span", "num", tdQ(x.change))),
        h("span", "tdm__at", tdTitled(h("span", "", tdQ(x.place), " · ", tdQ(x.system)), x.place),
          flags.length ? h("span", "tdr__notes", flags.map((y) => h("span", "", y))) : null),
        h("span", "tdm__keep", h("span", "num", tdQ(x.age)), h("span", "", tdQ(x.src))));
      return i < 2 ? n : countRow(n, i < 4 ? lv.mk2 : lv.mk4);
    }), m.more);
  }
  function tdOwn(d, lv) {                    // the reader's own: null nothing; no row `own.empty`
    const o = cbObj(d.own);
    if (!o) return null;
    const rows = cbList(o.rows);
    if (!rows.length) return h("div", "tdlist", h("div", "tdlist__h", tdCap(tdQ(o.title)), cbStr(o.sub) ? h("span", "tdlist__sub", o.sub) : null),
                               h("p", "tdm__empty", tdQ(o.empty)));
    return tdList(tdQ(o.title), o.sub, rows.map((r, i) => tdRow(r, i < 2 ? null : lv.own2)), o.more);
  }
  // the pinned run: its head (when, its source, "Finished" exactly when `finished` is true, Unpin), the title, `changed`,
  // the steps in the stop row's look (the "now" step the largest, never given way), the sum line
  function tdRun(r, lv) {
    const steps = h("div", "tdrun__steps");
    for (const s of cbList(r.steps)) {
      const st = TD_STEP.has(s.state) ? s.state : "open";
      const what = s.what === "buy" ? "Buy" : s.what === "sell" ? "Sell" : tdQ(s.what);
      const n = h("div", "tdst tdst--" + st, icon(TD_STEP.get(st), "tdst__i"), h("span", "tdst__w", st === "now" ? "Now" : what),
        h("div", "tdst__what", tdTitled(h("span", "tdst__do", tdQ(s.text)), s.text),
          h("span", "tdst__at", tdTitled(h("span", "", tdQ(s.place), " · ", tdQ(s.system)), s.place), s.here === true ? h("span", "gc__here", "here") : null,
            cbStr(s.done) ? h("span", "tdst__done", "· ", s.done) : null)),
        h("span", "tdst__p", h("b", "num", tdQ(s.price)), h("span", "num", tdQ(s.age)), h("span", "", tdQ(s.src))));
      steps.appendChild(st === "now" ? n : tdCut(n, st === "done" ? lv.done : lv.open));
    }
    const un = h("button", "pbtn pbtn--sm pbtn--quiet", icon("x"), "Unpin");
    un.type = "button";
    un.dataset.td = "unpin";
    un.addEventListener("click", (e) => change("/api/trade/pin", { key: null }, e.currentTarget, "The pin", null, e));
    const over = r.over_balance === true;
    return h("div", "",
      tdCut(h("div", "tdrun__k", tdCap([icon("pin"), "Pinned run"]), tdCut(h("span", "tdrun__when", tdQ(r.pinned), " · ", tdQ(r.source)), lv.runWhen),
        r.finished === true ? tdCap([icon("check"), "Finished"], "tdrun__fin") : null, tdCut(un, lv.runWhen)), lv.runHead),
      tdCut(tdTitled(h("div", "tdrun__title clamp2", tdQ(r.title)), r.title), lv.title),
      cbStr(r.changed) ? tdLine(r.changed, true) : null,
      steps,
      tdCut(h("div", "tdrun__sum",
        h("span", over ? "tdr__over" : "", "cost ", h("b", "num", tdQ(r.cost)), over ? [" ", icon("warn"), " over balance"] : null),
        h("span", "", "net ", h("b", "num", tdQ(r.net)), cbStr(r.net_how) ? [" ", h("span", "tdb__how", "(", r.net_how, ")")] : null),
        cbStr(r.fee) ? h("span", "tdb__how", r.fee) : null,
        tdCheck(r.check)), lv.sum));
  }
  /* ---- plan T964 stage SW5: the hold, "To sell" (H-G1 to H-G9; the design T969 the user chose on Dec 17, "Build it as
     drawn"). `desk.hold` drawn inside the desk after its head and before "Best route" (H-G3): the loads the log says were
     bought at a kiosk and not sold (never "aboard": VW-5), where each sells, about how much, how far that is trusted.
     Every text is a key's value or one of H-G1's captions ("To sell", "by the log", "Not carrying", "earlier session",
     "paid before fees", "a SCU", "Sell at", "old answer", "no check", "about", "over what you paid", "under what you
     paid", "Pin this sale", "Pin", "Pinned", "jump", "here", "#", "Undo", "+N more", "for an empty hold", the desk's
     "ok"); an unknown value is "?" in its place, and nothing of a model is set as markup. Looks by key only (H-G4),
     never by a word of a value: a sell row's amber bar and boxed tag by `check.tone`; `ship_note`, a `check` with tone
     "warn", a note's `note_tone` / `tone`, `gain_tone` (then "under what you paid") and `age_tone` in the warning look;
     "here" by `here`, "earlier session" by `earlier`, "old answer" by `asked.stale`, "no check" on a lead with no
     `check`; a group's note the find icon with `state` "ask", else the dot. The presses (H-G2), each once through
     change(): "Not carrying" `POST /api/trade/gone` {"lot": the group's id, "gone": true}, disabled exactly when
     `can_dismiss` is not true; Undo on `hold.gone` the same with false; a pin `POST /api/trade/pin` {"key": the row's
     key}, a pinned row's {"key": null}, a pin with no key disabled. The biggest figure of a sell row is its total
     ("about"), the gain under it (H-G9). What gives way is TD_HOLD_LV (H-G8). */
  const TD_HOLD_LV = Object.freeze({
    // no haul: while the hold has a group the route parts move up, so that they all give way before any of the first
    // load (H-G5); the 1st load's lot line and its best row never; with a pin the hold leaves whole at 3.35
    free: Object.freeze({ lines: 7.3, rows1: 5.18, more: 5.15, best: 5.1, g23rows: 5.0, g1rows34: 4.95, g1row2: 4.9, g23sell: 2.95,
                          g23by: 4.8, hsub: 2.78, ssub: 2.8, by: 2.65, check: 2.62, notes: 2.33, yours: 2.32, dismiss: 2.35, pin: 2.3,
                          firstPinned: 3.35 }),
    // under a haul (R-G7): the contract's blocks keep their place and the desk still leaves whole at 4.25 (the user's
    // "the contract wins"); inside it the route parts go first, then the hold's, from the edges in
    haul: Object.freeze({ lines: 7.3, rows1: 4.345, more: 4.34, best: 4.335, g23rows: 4.33, g1rows34: 4.325, g1row2: 4.32, g23sell: 4.315,
                          g23by: 4.31, hsub: 4.3, ssub: 4.3, by: 4.29, check: 4.29, notes: 4.28, yours: 4.28, dismiss: 4.27, pin: 4.27,
                          firstPinned: 4.26 }),
  });
  // the trip: minutes and the jump mark; "?" for unknown minutes
  function thTrip(r) {
    return [h("span", "th__trip", icon("clock"), h("span", "num", tdQ(r.trip))), r.jump === true ? h("span", "th__trip", icon("jump"), "jump") : null];
  }
  // a price that never shrinks (H-G5): the price "a SCU", its age (amber with `age_tone` "warn"), its source
  function thKeep(r, cls) {
    return h("span", "th__keep " + cls, h("b", "num", tdQ(r.price)), h("span", "th__u", "a SCU"),
      h("span", "num th__age" + (r.age_tone === "warn" ? " th__age--old" : ""), tdQ(r.age)), h("span", "th__src", tdQ(r.src)));
  }
  // the gain against what was paid: "over what you paid", or in the warning look "under what you paid" (by `gain_tone`)
  function thGain(r) {
    const warn = r.gain_tone === "warn";
    return h("span", "th__gain" + (warn ? " th__gain--warn" : ""), warn ? icon("warn") : null, h("b", "num", tdQ(r.gain)),
      " ", warn ? "under what you paid" : "over what you paid");
  }
  function thPin(r, big) {                    // "Pin this sale" on the best, "Pin" on the others; pinned: "Pinned", unpins
    const on = r.pinned === true, key = cbStr(r.key);
    const b = h("button", "pbtn pbtn--sm" + (big ? " th__pinb" : " pbtn--quiet tdpin"), icon("pin"), on ? "Pinned" : big ? "Pin this sale" : "Pin");
    b.type = "button";
    b.dataset.td = "pin";
    b.setAttribute("aria-pressed", on ? "true" : "false");
    if (!on && !key) b.disabled = true;
    b.addEventListener("click", (e) => change("/api/trade/pin", { key: on ? null : key }, e.currentTarget, "The pin", null, e));
    return b;
  }
  function thNotes(r) {                      // the check's notes, or an own row's `flags`, as the desk draws a row's notes
    const ck = cbObj(r.check);
    const notes = (ck ? (Array.isArray(ck.notes) ? ck.notes : []) : Array.isArray(r.flags) ? r.flags : []).filter((x) => cbStr(x));
    return notes.length ? h("span", "tdr__notes", notes.map((x) => h("span", "", x))) : null;
  }
  // the best sell row: the place the largest text, the total the largest figure ("about", H-G9), the gain under it, the
  // trip, the pin; `best_note` and `yours` under both columns
  function thBest(r, note, lv, keep) {
    const ck = cbObj(r.check);
    return h("div", "thb" + (ck && ck.tone === "warn" ? " thb--warn" : "") + (r.pinned === true ? " thb--pinned" : ""),
      h("div", "thb__at",
        tdTitled(h("div", "thb__p clamp2", tdQ(r.place)), r.place),
        h("div", "thb__sys", h("span", "thb__n num", "#", num(r.rank) ? String(r.rank) : "?"), h("span", "thb__s", tdQ(r.system)),
          r.here === true ? h("span", "gc__here", "here") : null, thTrip(r), thNotes(r)),
        thKeep(r, "thb__keep")),
      h("div", "thb__money",
        h("div", "thb__fetch", tdCap("about"), h("b", "num", tdQ(r.fetch))),
        cbStr(r.takes) ? h("div", "thb__takes", r.takes) : null,
        thGain(r),
        tdCut(thPin(r, true), keep ? lv.pin : null)),
      cbStr(note) ? h("div", "thb__line", tdLine(note, true)) : null,
      cbStr(r.yours) ? tdCut(h("div", "thb__line", tdLine(r.yours, false, "coin")), lv.yours) : null);
  }
  // another sell row: rank, place, system, here; the price (never shrinks); the check and a small pin; the meta line
  function thRow(r, at) {
    const ck = cbObj(r.check);
    const n = h("div", "ths" + (ck && ck.tone === "warn" ? " ths--warn" : "") + (r.pinned === true ? " ths--pinned" : ""),
      h("span", "ths__n num", "#", num(r.rank) ? String(r.rank) : "?"),
      h("div", "ths__at", tdTitled(h("span", "ths__p", tdQ(r.place)), r.place), h("span", "ths__sys", "· ", tdQ(r.system)),
        r.here === true ? h("span", "gc__here", "here") : null),
      thKeep(r, "ths__keep"),
      h("div", "ths__act", tdCheck(ck), thPin(r, false)),
      h("div", "ths__meta", h("span", "", tdCap("about"), " ", h("b", "num", tdQ(r.fetch))), cbStr(r.takes) ? h("span", "", r.takes) : null,
        thGain(r), thTrip(r), thNotes(r)),
      cbStr(r.yours) ? h("div", "ths__yours", tdLine(r.yours, false, "coin")) : null);
    return at === null || at === undefined ? n : countRow(n, at);
  }
  // the sell part of a group in state "ok": its caption line, the best, the other rows, "+N more". The caption line (H-G1):
  // SELL AT and `source.text` never shrink; `source.sub` gives way first (an ellipsis, whole in its title); "old answer"
  // and the tag are one unit at the line's end, which wraps whole to a second line where the three do not fit on one
  function thSell(g, lv, first, keep) {
    const src = cbObj(g.source) || {}, asked = cbObj(g.asked), best = cbObj(g.best);
    const ck = best ? cbObj(best.check) : null;
    const rows = cbList(g.rows);
    const list = h("div", "tdl", rows.map((r, i) => thRow(r, first ? (i === 0 ? lv.g1row2 : lv.g1rows34) : lv.g23rows)),
      cgMore("td-more", num(g.more) ? g.more : 0, ""));
    list.dataset.moreScope = "";
    return h("div", "thsell",
      h("div", "thsell__k", tdCap("Sell at"), h("b", "", tdQ(src.text)),
        cbStr(src.sub) ? tdCut(tdTitled(h("span", "thsell__sub", src.sub), src.sub), lv.ssub) : null,
        h("span", "thsell__end", asked && asked.stale === true ? tdCap([icon("clock"), "old answer"], "thsell__old") : null,
          tdCheck(ck) || h("span", "tdck tdck--none", "no check"))),
      best ? thBest(best, g.best_note, lv, keep) : null,
      rows.length || (num(g.more) && g.more > 0) ? list : null);
  }
  // a group (one commodity): the lot line, bought and paid, the ship, the kiosk's check, the note; then its sell part
  function thLot(g, lv, i, keep) {
    const first = i === 0, line = g.state === "not_asked";
    const ck = cbObj(g.check);
    const dis = h("button", "pbtn pbtn--sm pbtn--quiet", icon("x"), "Not carrying");
    dis.type = "button";
    dis.dataset.td = "gone";
    dis.disabled = g.can_dismiss !== true;
    dis.addEventListener("click", (e) => change("/api/trade/gone", { lot: g.id, gone: true }, e.currentTarget, "The hold", null, e));
    const head = h("div", "thl__k",
      tdTitled(h("span", "thl__c", tdQ(g.commodity)), g.commodity), h("span", "thl__n num", tdQ(g.amount)),
      cbStr(g.of) ? h("span", "thl__of", g.of) : null,
      g.earlier === true ? tdCap("earlier session", "thl__early") : null,
      tdCut(dis, first && !keep ? null : lv.dismiss));
    const by = h("p", "thl__by", h("span", "", tdQ(g.bought)), cbStr(g.sold) ? h("span", "", g.sold) : null,
      h("span", "", "paid before fees ", h("b", "num", tdQ(g.paid))), h("span", "", h("b", "num", tdQ(g.per_scu)), " a SCU"),
      h("span", "thl__ship", icon("ship"), h("b", "", tdQ(g.ship))));
    const n = h("div", "thl" + (line ? " thl--line" : "") + (first ? " thl--first" : ""), head,
      tdCut(by, first ? (keep ? lv.by : null) : lv.g23by),
      cbStr(g.ship_note) ? tdLine(g.ship_note, true, "ship") : null,
      ck && cbStr(ck.text) ? tdCut(tdLine(ck.text, ck.tone === "warn", "check"), ck.tone === "warn" || !keep ? null : first ? lv.check : lv.g23by) : null,
      cbStr(g.note) ? tdLine(g.note, g.note_tone === "warn", g.state === "ask" ? "find" : "dot") : null,
      g.state === "ok" ? tdCut(thSell(g, lv, first, keep), first ? null : lv.g23sell) : null);
    return line ? countRow(n, lv.lines) : n;      // the 1st group never gives way alone; with a pin the hold whole does
  }
  // the hold: its caption and sub-line, the undo, the groups, the notes, "+N more" (the groups the fit or the service
  // left out); with a pinned run it leaves whole, never its caption alone (`firstPinned`)
  function tdHold(hd, haul, pinned) {
    const lv = haul ? TD_HOLD_LV.haul : TD_HOLD_LV.free;
    const gone = cbObj(hd.gone), lots = cbList(hd.lots);
    const undo = gone ? h("button", "pbtn pbtn--sm pbtn--quiet", icon("later"), "Undo") : null;
    if (undo) {
      undo.type = "button";
      undo.dataset.td = "undo";
      undo.addEventListener("click", (e) => change("/api/trade/gone", { lot: gone.id, gone: false }, e.currentTarget, "The hold", null, e));
    }
    const groups = h("div", "thlots", lots.map((g, i) => thLot(g, lv, i, !pinned)), cgMore("td-more", num(hd.more) ? hd.more : 0, ""));
    groups.dataset.moreScope = "";
    return tdCut(h("div", "thold",
      h("div", "tdlist__h thold__h", tdCap([icon("box"), "To sell"], "thold__cap"), h("span", "thold__by", "by the log"),
        cbStr(hd.sub) ? tdCut(tdTitled(h("span", "tdlist__sub", hd.sub), hd.sub), lv.hsub) : null),
      gone ? h("div", "thold__gone", tdLine(tdQ(gone.text), false, "x"), undo) : null,
      lots.length ? groups : null,
      cbList(hd.notes).map((x) => tdCut(tdLine(tdQ(x.text), x.tone === "warn", "dot"), x.tone === "warn" ? null : lv.notes))),
      pinned && lots.length ? lv.firstPinned : null);
  }
  /* Plan T998 stage MG4 part P (M-G1 to M-G10; the design T1001 drew as placement A, the user's pick of Dec 18): the
     view Trade, the best margins for a trade bought here and sold within the system, and from it to another. One desk
     frame: the desk's head line as tdHead draws it, without the `for` line (mgHead: the coin, "Trade desk", the asked
     or busy line, the one Ask button), `desk.fail` (ruling c) as one warning line, then the margins block (`margins`,
     views.margins_block's own return). Every text is a key's value in a text node of its own, "?" for a null; the page's
     only words are the captions "Trade", "Trade desk", "Asking", "since", "old answer", "Best margins", "Buy", "Sell",
     "a SCU", "here", "Pin", "Pinned", "+N more" and "No trade desk". The looks by key only (M-M7): the warning look
     where `tone`, `age_tone`, `stock_tone` or `note_tone` is "warn" and for `fail` and `moved`; "here" where `here`
     is true; the pinned look where `pinned` is true; the old look where `asked.stale` is true; the find icon where
     `state` is "never". No sentence is read. Presses (M-G2), each through change() once: Ask `POST /api/trade/ask`
     {} (disabled exactly when `can_ask` is false or `busy` is set, reading "Asking" while busy; an answer with
     `started` false shows TD_STARTED), a row's Pin `POST /api/trade/pin` {"key": <its key>}, a pinned row's {"key":
     null} (tdPin). What gives way is MG_LV, highest first (M-G6, M-G7). Never: the view's head, the desk's head line
     and its button, `fail`, `moved`, a "warn" note, the "never" note, a division's head, its `empty`, its first row,
     and in any row the commodity, the margin, the percent, the check tag, the Pin, each end's word, place, system,
     price, age and source, a "warn" stock. The on-foot hands block goes before all of it (HANDS_FOOT_VIEWS, KY-V20). */
  const MG_LV = Object.freeze({
    row3out: 3.9, row3in: 3.85,          // the third row of the out list, of the within list
    sub23: 3.7,                          // the sub-lines of rows 2 and 3 (never a "warn" stock)
    row2out: 3.5, row2in: 3.45,          // the second row of the out list, of the within list
    note: 3.35,                          // a note with no tone, `state` "ok" only
    left: 3.3, above: 3.2, fees: 3.1,    // a division's `left` and `above`, the block's fee line
    age: 2.9,                            // a division's `age_note`
    sub1: 2.8,                           // row 1's sub-lines (never a "warn" stock)
    srcSub: 2.6,                         // the source line's `sub`
    src: 2.4,                            // the source line whole (M-G7, ruling e)
    cap: 2.2,                            // the block's caption line with `system.text`, `state` "ok" only (M-G7, ruling e)
  });
  // the check tag: boxed, amber, the warning icon exactly when `tone` is "warn"; the model's `word` and `detail` as given
  function mgCheck(c) {
    const k = cbObj(c);
    if (!k) return h("span", "tdck tdck--none", "?");
    const warn = k.tone === "warn";
    return h("span", "tdck mgck" + (warn ? " tdck--warn" : ""), warn ? icon("warn") : null, tdQ(k.word),
      cbStr(k.detail) ? h("span", "tdck__d", k.detail) : null);
  }
  // one end: its word, the place (two lines, then an ellipsis) with its `where`, system and "here", the price, age and
  // source (never shrink); under it the stock (amber by `stock_tone`, then never giving way) and, on the sell end, the
  // other buyers
  function mgEnd(word, e, others, subAt) {
    const x = cbObj(e) || {};
    const swarn = x.stock_tone === "warn";
    const bits = [cbStr(x.stock) ? h("span", "mge__stock" + (swarn ? " mge__stock--warn" : ""), swarn ? icon("warn") : null, x.stock) : null,
      cbStr(others) ? h("span", "mge__others", others) : null].filter((n) => n);
    const sub = bits.length ? h("div", "mge__sub", bits) : null;
    return h("div", "mge",
      h("span", "tde__w", word),
      tdTitled(h("span", "mge__at clamp2", h("span", "mge__place", tdQ(x.place)),
        h("span", "mge__sys", " · ", cbStr(x.where) ? [x.where, " · "] : null, tdQ(x.system)),
        x.here === true ? h("span", "gc__here", "here") : null), x.place),
      h("span", "mge__keep", h("b", "mge__p num", tdQ(x.price)),
        h("span", "mge__age num" + (x.age_tone === "warn" ? " mge__age--old" : ""), tdQ(x.age)), h("span", "mge__src", tdQ(x.src))),
      sub && !swarn ? tdCut(sub, subAt) : sub);
  }
  // a row: the commodity (two lines, then an ellipsis) and the trip; the percent, the check tag and the pin; the margin,
  // the row's largest figure, with "a SCU"; the two ends. `at` its level (null: it never gives way), counted on its
  // list's "+N more"
  function mgRow(r, at, subAt) {
    const ck = cbObj(r.check), trip = cbObj(r.trip);
    const tripLine = trip && (trip.jumps !== 0 || cbStr(trip.text))
      ? h("div", "mgr__trip", icon("jump"), h("span", "", tdQ(trip.text))) : null;
    const n = h("div", "mgr" + (ck && ck.tone === "warn" ? " mgr--warn" : "") + (r.pinned === true ? " mgr--pinned" : ""),
      h("div", "mgr__what", tdTitled(h("span", "mgr__c clamp2", tdQ(r.commodity)), r.commodity), tripLine),
      h("div", "mgr__act", h("span", "mgr__pct num", tdQ(r.margin_pct)), mgCheck(ck), tdPin(r, false)),
      h("div", "mgr__money", h("b", "mgr__m num", tdQ(r.margin)), h("span", "mgr__u", "a SCU")),
      h("div", "mgr__ends", mgEnd("Buy", r.buy, null, subAt), mgEnd("Sell", r.sell, r.more_buyers, subAt)));
    return at === null || at === undefined ? n : countRow(n, at);
  }
  // a division: its head on a hairline, `empty`, the rows (the first never gives way), "+N more", its small lines
  function mgDiv(dv) {
    const rows = cbList(dv.rows);
    const out = dv.key === "out";
    const lv = (k) => (k === 0 ? null : k === 1 ? (out ? MG_LV.row2out : MG_LV.row2in) : (out ? MG_LV.row3out : MG_LV.row3in));
    const list = h("div", "mgl", rows.map((r, k) => mgRow(r, lv(k), k === 0 ? MG_LV.sub1 : MG_LV.sub23)),
      cgMore("td-more", num(dv.more) ? dv.more : 0, ""));
    list.dataset.moreScope = "";
    return h("div", "mgd",
      h("div", "tdlist__h mgd__h", tdCap(tdQ(dv.head))),
      cbStr(dv.empty) ? h("p", "mgd__empty", dv.empty) : null,
      rows.length || (num(dv.more) && dv.more > 0) ? list : null,
      cbStr(dv.age_note) ? tdCut(tdLine(dv.age_note, false, "clock"), MG_LV.age) : null,
      cbStr(dv.above) ? tdCut(tdLine(dv.above, false, "dot"), MG_LV.above) : null,
      cbStr(dv.left) ? tdCut(h("p", "mgd__left", dv.left), MG_LV.left) : null);
  }
  // the block: its caption and the system line, the source line, `moved`, the note, the two divisions, the fee line
  function mgBlock(mg) {
    const st = mg.state, sys = cbObj(mg.system) || {}, src = cbObj(mg.source);
    const warn = mg.note_tone === "warn";
    return h("div", "mg",
      tdCut(h("div", "tdlist__h mg__h", tdCap([icon("sell"), "Best margins"], "mg__cap"), h("span", "mg__sys", tdQ(sys.text))),
        st === "ok" ? MG_LV.cap : null),
      st === "ok" && src ? tdCut(h("p", "tdh__src mg__src", h("b", "", tdQ(src.text)), cbStr(src.sub) ? cut(h("span", "", src.sub), MG_LV.srcSub) : null),
        MG_LV.src) : null,
      cbStr(mg.moved) ? tdLine(mg.moved, true) : null,
      cbStr(mg.note) ? tdCut(tdLine(mg.note, warn, st === "never" ? "find" : "dot"), warn || st !== "ok" ? null : MG_LV.note) : null,
      st === "ok" ? h("div", "mg__divs", cbList(mg.divisions).map(mgDiv)) : null,
      st === "ok" && (cbStr(mg.fee_own) || cbStr(mg.fees))
        ? tdCut(h("p", "mg__fees", [mg.fee_own, mg.fees].filter((x) => cbStr(x)).join(" · ")), MG_LV.fees) : null);
  }
  // the head: tdHead's first line (the coin, "Trade desk", the asked or busy line) and the one button; no `for` line
  function mgHead(d) {
    const busy = d.busy !== null && d.busy !== undefined;
    const bz = cbObj(d.busy) || {}, asked = cbObj(d.asked);
    const old = !!asked && asked.stale === true;
    const when = busy ? h("span", "tdh__asked tdh__asked--busy", icon("clock"), tdQ(bz.text), " since ", tdQ(bz.when))
      : asked ? h("span", "tdh__asked" + (old ? " tdh__asked--old" : ""), icon("clock"), tdQ(asked.text), " · ", tdQ(asked.age),
                  old ? [" · ", tdCap("old answer")] : null)
      : null;
    const btn = h("button", "pbtn tdh__btn", icon("find"), busy ? "Asking" : tdQ(d.ask_word));
    btn.type = "button";
    btn.dataset.td = "ask";
    btn.disabled = d.can_ask === false || busy;
    btn.addEventListener("click", (e) => change("/api/trade/ask", {}, e.currentTarget, "The trade desk",
      (a) => { if (a && a.started === false) toast(TD_STARTED); }, e));
    return h("div", "tdh", h("div", "tdh__k", icon("coin"), tdCap("Trade desk"), when), btn);
  }
  /* The view Trade (M-R1, M-G9): its head, then one desk frame with mgHead, `desk.fail` and the margins; `off` a string
     (the desk off, or a replay) draws the view's empty block "No trade desk" with that sentence and nothing else, and
     `off` null with `desk` null the same block with "?". `margins` null draws the head alone. */
  function vTrade(m, b) {
    const out = [headBlock("trade", null, b)];
    if (cbStr(m.off)) { out.push(emptyBlock("No trade desk", m.off)); return out; }
    const d = cbObj(m.desk), mg = cbObj(m.margins);
    if (!d) { out.push(emptyBlock("No trade desk", "?")); return out; }
    out.push(B("desk", "frame td mgv", { desk: d, mg: mg }, (x) => h("div", "", mgHead(x.desk),
      cbStr(x.desk.fail) ? tdLine(x.desk.fail, true) : null, x.mg ? mgBlock(x.mg) : null)));
    return out;
  }
  function tdBlocks(m, haul) {               // the pinned run, then the desk; none without the keys (R-G1, R-G3)
    const out = [];
    const run = cbObj(m.run), desk = cbObj(m.desk);
    if (run) out.push(B("run", "frame td-run", { run: run, haul: haul }, (x) => tdRun(x.run, x.haul ? TD_LV.haul : TD_LV.free)));
    if (desk) out.push(B("desk", "frame td", { desk: desk, haul: haul, pinned: !!run }, (x) => {
      const d = x.desk, lv = x.haul ? TD_LV.haul : TD_LV.free;
      const ok = d.state === "ok";
      const best = ok ? cbObj(d.best) : null;
      const own = !!cbObj(d.source) && d.source.kind === "own";
      // plan T964 (H-G3, H-G8): the hold after the head; while it has a group the best route ("for an empty hold") and
      // More routes are one unit that gives way before any of the first load, at the hold's levels
      const hd = cbObj(d.hold), held = !!hd && cbList(hd.lots).length > 0;
      const hl = x.haul ? TD_HOLD_LV.haul : TD_HOLD_LV.free;
      const rlv = held ? Object.assign({}, lv, { rows1: hl.rows1, more: hl.more }) : lv;
      return tdCut(h("div", "", tdHead(d, ok),
        hd ? tdHold(hd, x.haul, x.pinned) : null,
        best && held ? tdCut(h("div", "tdroute", tdBest(best, d.best_note, null, own, true), tdMore(d, rlv)), hl.best) : null,
        best && !held ? tdBest(best, d.best_note, x.pinned ? lv.bestPinned : lv.best, own, false) : null,
        best && !held ? tdMore(d, rlv) : null,
        ok ? tdCut(tdMarket(d, lv), lv.market) : null,
        ok ? tdCut(tdOwn(d, lv), lv.own) : null), held && !x.pinned && !x.haul ? null : lv.desk);
    }));
    return out;
  }

  function vCargo(m, b) {
    const man = cbObj(m.manifest);
    // stage CG2 part B2: the quiet way to the goods table in the head, only with nothing on the view to start from (no
    // contract, no trade, no card, no buy-here) and while the goods catalog has a revision
    const quiet = !m.contract && !man && !m.trade && !cgGoodsOf(m).length && !cgBuyHereOf(m) && gtCatalogNamed(b);
    const out = [headBlock("cargo", m.head, b, undefined, quiet ? "goods" : null)];
    const tracked = trackedBlock(m);   // stage B5: the contract the game tracks
    if (tracked) out.push(tracked);
    // stage CG2 part A1: with a manifest (from one contract on) its figures, its stops and the record
    const manFigs = (d) => [cgLeftFig(d.man.left, d.man.total), cgGridFig(d.man.grid)];
    // No stop under way: the next step leads (the model's `next` when it has one, else the trade's
    // sentences), and the grid's size is a plain figure beside it, not the hero.
    // (`step`, not `lead`: that name is the builder lead(), plan T390 stage W2)
    const tr = m.trade || {};
    const step = m.this_stop ? null : (m.next || tr.sell || tr.bought || null);
    // stage P5: where the bought commodity sells best (`trade.best`), under the "Bought ..." line wherever it is drawn
    const best = (Array.isArray(tr.best) ? tr.best : []).filter((x) => x && typeof x === "object" && pkStr(x.price)).slice(0, BEST_MAX);
    const bestInLead = !!step && step === tr.bought;
    const manShown = !!man && !!(cbObj(man.left) || cbObj(man.grid));
    if (!m.this_stop && (step || (man ? manShown : m.grid || m.contract_total))) {
      const data = { lead: step, total: m.contract_total, grid: m.grid, best: bestInLead ? best : [] };
      if (man) Object.assign(data, { total: null, grid: null, man: man });
      out.push(B("lead", "act__hero cargo__lead frame", data, (d) => h("div", "",
        h("div", "cargo__next", cap(d.lead ? "Next step" : "No stop under way"),
          d.lead ? lead("p", "next", d.lead, "sentence", 3) : h("p", "cargo__none", "No pickup or drop-off is under way."),
          d.best.length ? bestLines(d.best) : null),
        d.man ? (manShown ? h("div", "figs cargo__figs", manFigs(d)) : null)
        : d.total || d.grid ? h("div", "figs cargo__figs",
          d.total ? fig("Contract", d.total.big, d.total.unit, d.total.sub) : null,
          d.grid ? fig(d.grid.title || "Cargo grid", d.grid.big, d.grid.unit, d.grid.sub) : null) : null)));
    } else if (m.this_stop && man) {
      out.push(B("hero", "act__hero figs frame cg-hero", { stop: m.this_stop, man: man }, (d) => {
        const n = h("div", "");
        n.appendChild(fig(d.stop.here ? "This stop · you are here" : "This stop", d.stop.big, d.stop.unit, d.stop.sub,
                          { cls: "fig--main" + (d.stop.here ? " fig--here" : "") + (/[^\d.,]/.test(d.stop.big || "") ? " fig--word" : "") }));
        for (const f of manFigs(d)) if (f) n.appendChild(f);
        return n;
      }));
    } else if (m.this_stop) {
      out.push(B("hero", "act__hero figs frame", { stop: m.this_stop, total: m.contract_total, grid: m.grid }, (d) => {
        const n = h("div", "");
        if (d.stop) {
          n.appendChild(fig(d.stop.here ? "This stop · you are here" : "This stop", d.stop.big, d.stop.unit, d.stop.sub,
                            { cls: "fig--main" + (d.stop.here ? " fig--here" : "") + (/[^\d.,]/.test(d.stop.big || "") ? " fig--word" : "") }));   // `verified` not drawn (T221)
        }
        if (d.total) n.appendChild(fig("Contract", d.total.big, d.total.unit, d.total.sub));
        if (d.grid) n.appendChild(fig(d.grid.title || "Cargo grid", d.grid.big, d.grid.unit, d.grid.sub));
        return n;
      }));
    }
    if (m.keys && m.keys.length && !rigHidden()) {
      out.push(B("keys", "act__next", m.keys, (d) => cut(h("p", "", h("span", "cap", "At a stop"),
        h("span", "keys", d.map((k) => h("span", "key", t("kbd", "", k.where), t("span", "", k.what))))), 4)));
    }
    // stage CG2 part A2: the trade blocks (the cards or the switch alone, buy-here) before the trade pane with
    // no haul, after the contract row under one (D4); the trades after them
    const haul = !!(m.contract || man);
    const tblocks = cgTradeBlocks(m, b, haul);
    // plan T943 stage TD4 (R-G3): the pinned run and the desk before the trade blocks with no haul, after the contract
    // row under one
    const tdb = tdBlocks(m, haul);
    if (!haul) out.push(...tdb, ...tblocks);
    if (m.contract || m.trade || m.earned || man) {
      const data = { contract: m.contract, stops: m.stops || [], trade: m.trade, earned: m.earned, used: step, best: bestInLead ? [] : best };
      if (man) Object.assign(data, { stops: [], man: man, brief: cbObj(m.brief), pickup: cbObj(m.pickup) });
      out.push(B("main", "act__main" + (man ? " cg-main" : ""), data, (d) => {
        const row = h("div", "");
        if (d.contract) {
          const card = contractCard(d.contract, "normal", d.stops);
          // the card's title is a unit of the fit on Cargo with a manifest, the last to go (PG-19)
          const title = d.man ? card.querySelector(":scope > .contract__title") : null;
          if (title) cut(title, 1.9);
          row.appendChild(card);
        }
        // the side pane: the manifest, the record under it, and the built trade pane's lines after them
        const side = d.man ? h("div", "act__ref frame cg-side", cgManifest(d.man, d.pickup), cgRecord(d.brief)) : null;
        if (side) row.appendChild(side);
        const said = d.trade ? [d.trade.bought, d.trade.sell].filter((x) => x && x !== d.used) : [];   // the lead's sentence is not said twice
        if (said.length || d.earned || d.best.length) {
          const ref = side ? cut(h("section", "ref cg-trade"), 4) : cut(h("div", "act__ref frame"), 4);
          // the best prices under the "Bought" line (stage P5), else at the pane's foot
          const at = d.trade && d.trade.bought && said.indexOf(d.trade.bought) >= 0 ? said.indexOf(d.trade.bought) : said.length - 1;
          if (said.length || d.best.length) ref.appendChild(h("div", "ref", cap("Trade"), said.map((x, i) => [t("p", "", x, 3), i === at && d.best.length ? bestLines(d.best) : null]),
                                                         said.length ? null : bestLines(d.best)));
          if (d.earned) ref.appendChild(h("div", "earn", cap("Earned this session"), h("b", "num", d.earned.big), h("span", "earn__u", d.earned.unit || "aUEC")));
          (side || row).appendChild(ref);
        }
        return d.man ? row : cut(row, 2);       // with a manifest the row has no level: it holds the current objective
      }));
    }
    if (haul) out.push(...tdb, ...tblocks);
    const trades = cgTradesOf(m.trades);
    if (trades) out.push(B("trades", "act__ref frame cg-trades", { tr: trades, haul: haul, desk: tdb.length > 0 }, (d) => cgTrades(d.tr, d.haul, d.desk)));
    if (!m.this_stop && !step && !m.contract && !m.trade && !m.grid && !tblocks.length && !tdb.length) {   // TD4: not beside the desk (G5)
      // its second line the user's words (Dec 9, stage CG2 part A2): no screen says "aboard" or "loaded"
      out.push(emptyBlock("No haul or trade under way", "Stops come from contracts and trades from the log; the log cannot see the cargo grid."));
    }
    if (m.controls) {
      const keys = new Set((m.keys || []).map((k) => k.where + "|" + k.what));
      out.push(controlsBlock(Object.assign({}, m.controls, { items: m.controls.items.filter((x) => !keys.has(x.where + "|" + x.what)) }), 3));
    } else out.push(handsHere(3));
    // `m.unverified` (a shape no log has shown yet) is not drawn: the page shows what things do (T221)
    return out;
  }

  function vMission(m, b) {
    const c = m.contract;
    const out = [headBlock("mission", c ? [c.kind_name, c.unmapped ? "not in the contract table" : null].filter(Boolean).join(" · ") : null, b)];
    if (!c) {
      out.push(emptyBlock("No contract active", "Accepted contracts show here with their objectives."));
      return out;
    }
    out.push(B("main", "mission", { c: c, go: m.go_next, others: m.others }, (d) => {
      const row = h("div", "", contractCard(d.c, "full"));
      const side = h("div", "mission__side");
      if (d.go) {
        side.appendChild(h("div", "mission__where frame", cap("Go next"),
          h("p", "where__place", icon("pin"), t("span", "", d.go.place || "Follow the contract's marker", 2)),
          d.go.sub ? t("p", "where__sub", d.go.sub, 2) : null));
      }
      const o = d.others || { count: 0, items: [] };
      if (o.count > 0) {
        side.appendChild(cut(h("div", "mission__others frame",
          h("h2", "label", h("span", "cap", "Also accepted"), h("span", "asof", o.count + " more")),
          h("ul", "others", (o.items || []).map((x, i) => countRow(h("li", "other", t("b", "other__title", x.title), t("span", "other__giver", x.giver || ""),
            x.objective ? t("span", "other__obj", x.objective, 2) : null), 5 + i)),
            moreLine("li", "other other--more", "below", (o.count || 0) - (o.items || []).length, true))), 4));
      }
      if (side.childNodes.length) row.appendChild(side);
      return row;
    }));
    return out;
  }

  function vRefinery(m, b) {
    const st = m.station || {};
    const out = [headBlock("refinery", st.name, b, new Set((m.timers || []).map((x) => x.id)))];
    const mine = (m.timers || []).find((x) => x.state === "running") || null;
    out.push(B("hero", "act__hero refhero frame", { st: st, method: m.method, timer: mine }, (d, live) => {
      const n = h("div", "", h("div", "refhero__main", cap("Station"),
        lead("p", "refhero__name", d.st.short || d.st.name || "?", "name", 1),      // no station known: "?" (stage P5)
        d.st.name && d.st.name !== d.st.short ? t("p", "refhero__sub", d.st.name) : null,
        d.method ? h("p", "refhero__method", h("span", "cap", "Method"), t("b", "", d.method.name), d.method.detail ? t("span", "refhero__detail", d.method.detail) : null) : null));
      if (d.timer) {
        n.appendChild(h("div", "refhero__count", cap("Order here"), timerFig(d.timer, "count__fig", live), timerMeter(d.timer, live),
                        t("p", "count__sub", d.timer.label + " · " + d.timer.text, 2)));
      }
      return n;
    }));
    const refine = m.refine || [], leave = m.leave || [];
    const ts = (m.timers || []).filter((x) => !mine || x.id !== mine.id);
    const done = m.done_here || [];
    // stage P5: rows from the tables (`refine_from` "picks" or "place"): the picked ores, or the best
    // bonuses here, each dated (a better station on the picked ores only); drawn where the plan's "Refine here"
    // stands, the pane with no level as that one, its rows past the third counted (T435 rulings 1a, 1b)
    const tableHead = m.refine_from === "picks" ? "Your picked ores" : m.refine_from === "place" ? "Best bonuses here" : null;
    if (refine.length || leave.length || ts.length || done.length || m.sold_ore || m.note) {
      out.push(B("panes", "refpanes", { refine: refine, leave: leave, ts: ts, done: done, sold: m.sold_ore, note: m.note, mine: !!mine,
                                        head: tableHead }, (d, live) => {
        const row = h("div", "");
        if (d.refine.length && d.head) {
          // T435 ruling 1a: the first three rows stand; each after the third is a counted row at 6 (above every
          // pane this view drew before; at one level the later goes first), a row whole with its second line,
          // and "+N more" says how many went. Ruling 1b: "better" only on the picked ores' rows.
          const place = d.head === "Best bonuses here";
          row.appendChild(h("section", "act__ref frame refpick", h("div", "ref",
            h("h2", "hblk__h", h("span", "cap", d.head), h("span", "asof", "bonuses crowd-reported")),
            d.refine.map((x, i) => (i > 2 ? countRow(refPickRow(x, place), 6) : refPickRow(x, place))),
            moreLine("p", "prow__more", "below", 0))));
        } else if (d.refine.length) {
          row.appendChild(h("div", "act__ref frame", h("div", "ref", cap("Refine here"),
            d.refine.map((x) => h("p", "rrow rrow--big", t("span", "rrow__k", x.ore), t("span", "rrow__at", x.date ? "reported " + dateWords(x.date) : "no report"),
              x.bonus ? h("b", "num" + (x.positive ? " pos" : " neg"), x.bonus) : h("span", "rrow__nob", "–"))))));
        }
        if (d.leave.length) {
          row.appendChild(cut(h("div", "act__ref frame", h("div", "ref", cap("Leave out"),
            d.leave.map((x) => h("p", "rrow rrow--big", t("span", "rrow__k", x.ore), t("span", "rrow__at", x.why || ""), h("span", "rrow__nob", icon("x")))))), 3));
        }
        if (d.ts.length) row.appendChild(cut(h("div", "act__ref frame", cap(d.mine ? "Other orders here" : "Orders at this station"), timerRows(d.ts, live)), 4));
        const side = h("div", "act__ref frame");
        if (d.note) side.appendChild(h("div", "ref", cap("The plan says"), t("p", "", d.note, 3)));
        if (d.done.length) side.appendChild(h("div", "ref", cap("Completed here this session"), d.done.map((x) => t("p", "", x.text + (x.count > 1 ? " (" + x.count + ")" : ""), 2))));
        if (d.sold) side.appendChild(h("div", "ref", cap("Sold here"), h("p", "", "Ore was sold to this refinery this session (the log does not say what).")));
        if (side.childNodes.length) row.appendChild(cut(side, 5));
        return row;
      }));
    }
    return out;
  }

  /* The Crafting view (a card; the AC3 brief's
     "THE DESIGN", part V), picked by hand only. The model is views.crafting_view's (STATE.md, "`crafting`"): every word,
     figure and time is the model's, drawn as text; the page adds only its fixed captions, and words the two actions from
     the card and the message's picks. Three states: `table_missing`, the head and the empty block; `nothing_picked`, the
     blueprint table in the view's place (`v--table`, no Back), drawn only with a `picks.crafts` group; else the cards, full
     with one or two, half cards exactly from three (`.bpcs--half`). A model with no `cards` list draws the head alone.
     What gives way, highest first, a kind of line from every card at once (`data-group`, as Mining's cards): REFINE 2.9,
     FOUND 2.8, "Quality moves" 2.7, FROM's rows past the first 2.6, the whole FROM 2.55; then the cards after the first,
     the last first, 2.1, counted on "+N more picked". A card's head, needs and actions never give way while it is drawn.
     Each "+N more" is the model's count with what the fit dropped: the cards' (`more`), a card's FROM (`from.more`); the
     one under the needs is `needs_more` alone (a need is never dropped). Scopes of their own (`data-more-scope`) keep
     each count to its own rows. */
  const CRF_CUT = { refine: 2.9, found: 2.8, stats: 2.7, from2: 2.6, from: 2.55, card: 2.1 };
  const CRF_CARDS = 4;                // views.MAX_CRAFT_CARDS: no count of the model is lowered
  const CRF_ALT = "One of the options the recipe accepts: not all of them are needed";
  function vCrafting(m, b) {
    const picks = picksOf(b);
    const group = picks ? pkObj(picks.crafts) : null;
    const cards = Array.isArray(m.cards) ? m.cards.filter((c) => pkObj(c)) : null;
    if (m.table_missing === true) {
      return [headBlock("crafting", null, b), emptyBlock("No blueprint table", "This service has no blueprint table, so there is nothing to pick or craft from.")];
    }
    if (m.nothing_picked === true && group) {          // the blueprint table in the view's place (`c5`), as Mining's ore table
      if (!bt.viewRoot || !bt.viewRoot.isConnected) btViewOpening();
      return [B("otab", "otab otab--bp", {}, btViewRoot)];
    }
    const out = [headBlock("crafting", null, b, undefined, group && cards && cards.length ? "blueprints" : null)];
    if (!cards || !cards.length) return out;
    const shown = cards.slice(0, CRF_CARDS);
    // "Pick its ores" is worded from the message's own picks (the ore table's pkStored(), read from this message: the
    // picker hears it after the view is drawn); null without an ore picks list (an older service: no control)
    const ores = picks && Array.isArray(picks.ores)
      ? picks.ores.filter((x) => pkObj(x) && pkStr(x.ore)).map((x) => ({ ore: x.ore, min_quality: pkQuality(x.min_quality) })) : null;
    out.push(B("cards", "act__hero bpcs frame", {
      cards: shown, more: (num(m.more) && m.more > 0 ? Math.floor(m.more) : 0) + cards.length - shown.length,
      text: pkStr(m.picked_text), left: Number.isInteger(m.left_out) && m.left_out > 0 ? m.left_out : 0,
      half: shown.length >= 3, ways: ctCatalogNamed(b), ores: ores,
      max: picks && num(picks.max_ores) && picks.max_ores >= 1 ? Math.floor(picks.max_ores) : MAX_PICKS,
    }, (d) => {
      const n = h("div", "");
      n.dataset.moreScope = "";
      if (d.text || d.left) {
        n.appendChild(h("div", "crf__top", d.text ? t("p", "ores__from", d.text) : null,
                        d.left ? h("p", "crf__left", icon("dot"), h("span", "", BT_LEFT_OUT + ":"), h("span", "num", String(d.left))) : null));
      }
      const box = h("div", "bpcs__cards" + (d.half ? " bpcs--half" : d.cards.length === 2 ? " bpcs--two" : ""));
      d.cards.forEach((c, i) => {
        const card = crfCard(c, d);
        if (i > 0) countRow(card, CRF_CUT.card, pkStr(c.name) || "a blueprint");
        box.appendChild(card);
      });
      n.appendChild(box);
      n.appendChild(crfMore("bpcs__more", d.more, "picked"));
      return n;
    }));
    return out;
  }
  function crfMore(cls, base, word) { // "+N more" (the design's form, as the tracker's), or "+N more picked"
    const n = moreLine("p", cls, "below", base);
    n.dataset.word = word || "";
    writeMoreOne(n);
    return n;
  }
  function crfKind(node, kind) {      // a kind of card line: it leaves every card at once
    node.dataset.group = kind;
    return cut(node, CRF_CUT[kind]);
  }
  function crfCard(c, d) {
    const kind = pkStr(c.kind), time = pkStr(c.time);
    const needs = h("section", "bpc__needs",
                    d.half ? null : h("h3", "bneeds__h", h("span", "cap", "Needs"), h("span", "cap", "Amount"), h("span", "cap", "Quality")),
                    h("ul", "bneeds", (Array.isArray(c.needs) ? c.needs : []).filter((x) => pkObj(x)).map(crfNeed)));
    needs.dataset.moreScope = "";
    needs.appendChild(crfMore("bneeds__more", c.needs_more));
    return h("section", "bpc" + (d.half ? " bpc--half" : ""),
             h("header", "bpc__head", t("h2", "bpc__name", c.name, 2),
               kind || time ? h("p", "bpc__sub", kind ? h("span", "bpc__kind", kind) : null,
                                time ? h("span", "bpc__time", icon("clock"), h("b", "num", time)) : null) : null),
             needs,
             pkStr(c.stats) ? crfKind(h("p", "bpc__stats", c.stats), "stats") : null,
             crfFrom(c.from, d.ways),
             crfActs(c, d));
  }
  /* A need: what, amount, quality (an empty cell when null), and its FOUND and REFINE lines (beside it on a full card, under
     it on a half card: the stylesheet's). A choice (`alt` true) draws the ring, the tag and its title together, never one. */
  function crfNeed(x) {
    const alt = x.alt === true;
    const tag = alt ? h("span", "bneed__alt", "A choice") : null;
    if (tag) tag.title = CRF_ALT;
    const dot = h("span", "bneed__dot");
    dot.setAttribute("aria-hidden", "true");
    const subs = [["found", "Found"], ["refine", "Refine"]].filter(([k]) => pkStr(x[k]))
      .map(([k, w]) => crfKind(h("p", "bneed__sub", h("span", "bneed__k", w), t("span", "", x[k])), k));
    return h("li", "bneed" + (alt ? " bneed--alt" : ""),
             h("span", "bneed__w", dot, t("span", "bneed__what", x.what, 2), tag),
             h("b", "bneed__amt num", pkStr(x.amount) || ""),
             h("span", "bneed__q" + (pkStr(x.quality) ? " num" : ""), pkStr(x.quality) || ""),
             subs.length ? h("div", "bneed__subs", subs) : null);
  }
  /* FROM, three ways (`c4`): `from` null, nothing at all; no rows, the caption and "No contract family hands it out"; else a
     row a family, each a button into the contract table at it (ctOpenTable's `family`), or plain text with no way in. */
  function crfFrom(f, ways) {
    const fr = pkObj(f);
    if (!fr || !Array.isArray(fr.rows)) return null;
    const rows = fr.rows.filter((r) => pkObj(r));
    const sec = crfKind(h("section", "bpc__from", h("h3", "cap", "From")), "from");
    if (!rows.length) {
      sec.appendChild(h("p", "bpc__none", icon("dot"), "No contract family hands it out"));
      return sec;
    }
    sec.dataset.moreScope = "";
    sec.appendChild(h("ul", "frows", rows.map((r, i) => {
      const li = h("li", "", crfFromRow(r, ways));
      if (i > 0) crfKind(countRow(li, CRF_CUT.from2, pkStr(r.text) || "a family"), "from2");
      return li;
    })));
    sec.appendChild(crfMore("frows__more", fr.more));
    return sec;
  }
  function crfFromRow(r, ways) {
    const kids = [t("span", "frow__t", r.text), h("span", "frow__c num", pkStr(r.chance) || "")];
    if (!ways) return h("div", "frow frow--text", kids);
    const btn = h("button", "frow", kids, icon("find"));
    btn.type = "button";
    const family = pkStr(r.family);
    btn.addEventListener("click", (e) => { if (e.detail < 2) ctOpenTable(null, family); });
    return btn;
  }
  /* The two actions. "Pick its ores" stands exactly when `pick_ores` is not empty and the message
     has its ore picks: the stored picks as they are, then the card's ores not among them (compared exactly), while that
     stays within `max_ores`; past it the words say its ores replace yours and the request holds `pick_ores` alone; with
     every ore already picked, disabled. "Start a timer" stands exactly when `timer_min` is a whole number of 1 or more: the
     words carry `time` (the catalog's, rounded down), the request `timer_min` (rounded up), on purpose. */
  function crfActs(c, d) {
    const acts = [];
    const want = (Array.isArray(c.pick_ores) ? c.pick_ores : []).filter((x) => pkObj(x) && pkStr(x.ore));
    if (want.length && d.ores) {
      const have = new Set(d.ores.map((x) => x.ore));
      const one = (x) => ({ ore: x.ore, min_quality: x.min_quality === undefined ? null : x.min_quality });
      const add = want.filter((x) => !have.has(x.ore)).map(one);
      const over = d.ores.length + add.length > d.max;
      const btn = pkButton("bpc__pick", "pick", over ? "Pick its ores in place of yours" : "Pick its ores", (e) => {
        if (add.length) change("/api/picks/ores", { ores: over ? want.map(one) : d.ores.concat(add) }, e.currentTarget, "The pick list", null, e);
      });
      if (!add.length) { btn.disabled = true; btn.title = "Its ores are already picked"; }
      else if (over) btn.title = "Your picked ores and this card's would pass six: its ores replace yours";
      acts.push(btn);
    }
    if (Number.isInteger(c.timer_min) && c.timer_min >= 1) {
      const name = pkStr(c.name) || "";
      const btn = pkButton("pbtn--quiet", "clock", pkStr(c.time) ? ["Start a timer · ", h("b", "num", c.time)] : "Start a timer",
                           (e) => change("/api/timers/add", { label: name, minutes: c.timer_min }, e.currentTarget, "The timer", null, e));
      btn.title = "A quick timer named " + name;
      acts.push(btn);
    }
    return acts.length ? h("div", "bpc__acts", acts) : null;
  }

  /* Selling (stage P5 adds): rows from the tables (`rows_from` "picks" or "place") are the
     table "Your picked ores" or "This terminal pays most for": What, Here (the price here and its
     date, empty with none) and Best elsewhere ("best", the price, its date, "at" and the place, which
     alone shortens). The rows keep the plan rows' levels (3 + their place past the fourth). With no
     price table (`prices_note`) the picks' head stands with the model's one line. Picks with no place
     known: the head's place reads "?". With no plan loaded and nothing to list: "No sell list here",
     with that one line under it when the model sends it (T435 FX-10); with a plan, the plan's words. */
  /* A Selling row of the picks' shape (What, Here, Best elsewhere; T435), and under the name of a `goods` row its
     `why` as a tag (stage CG2 part A2): "Bought" where it is "bought", "Picked" where it is "picked", none else. */
  const SELL_WHY = new Map([["bought", "Bought"], ["picked", "Picked"]]);
  function sellPickRow(x, why) {
    const bt = x.best && typeof x.best === "object" && pkStr(x.best.price) ? x.best : null;
    return h("div", "sr sr--p",
      h("span", "sr__what", t("b", "", x.what, 1), SELL_WHY.has(why) ? h("span", "cap sr__why sr__why--" + why, SELL_WHY.get(why)) : null),
      h("span", "sr__here", pkStr(x.uex) ? [h("span", "sr__price num", x.uex), pkStr(x.uex_date) ? [" ", fdate(x.uex_date)] : null] : null),
      bt ? datedLine("span", "sr__best", ["best ", h("b", "", bt.price), pkStr(bt.date) ? [" ", fdate(bt.date)] : null], pkStr(bt.at))
         : h("span", "sr__best"));
  }

  function vSelling(m, b) {
    const tableHead = m.rows_from === "picks" ? "Your picked ores" : m.rows_from === "place" ? "This terminal pays most for" : null;
    const out = [headBlock("selling", m.where || (m.rows_from === "picks" ? "?" : null), b)];
    // stage CG2 part A2: "Your goods" (`goods`: the open buy's commodity, then the picked goods showing) above the
    // place's or the plan's table; while it stands, the rows of both tables past the second give way at 4, counted
    // (the table under it first, being later in the page), and past the fourth as the table's always did
    const goods = cbList(m.goods).filter((x) => cbStr(x.what));
    const shared = goods.length > 0;
    const sellCut = (r, i) => (i > 3 ? countRow(r, 3 + i) : shared && i > 1 ? countRow(r, 4) : r);
    if (goods.length) {
      out.push(B("goods", "selltab frame cg-goods", goods, (d) => h("div", "sr__grid", h("h2", "sr__from", h("span", "cap", "Your goods")),
        h("div", "sr sr--p sr--head", h("span", "cap", "What"), h("span", "cap sr__n", "Here"), h("span", "cap", "Best elsewhere")),
        d.map((x, i) => sellCut(sellPickRow(x, x.why), i)), moreLine("p", "sr__more", "below", 0))));
    }
    const rows = m.rows || [];
    const note = m.rows_from === "picks" ? pkStr(m.prices_note) : null;
    if (tableHead && (rows.length || note)) {
      const flat = rows.find((x) => pkStr(x.note));
      out.push(B("rows", "selltab frame", { head: tableHead, note: note, flat: flat ? flat.note : null, rows: note ? [] : rows, shared: shared }, (d) => {
        const top = h("h2", "sr__from", h("span", "cap", d.head), d.flat && !d.note ? t("span", "asof", d.flat) : null);
        if (d.note) return h("div", "", top, t("p", "hblk__none", d.note, 2));
        const head = h("div", "sr sr--p sr--head", h("span", "cap", "What"), h("span", "cap sr__n", "Here"), h("span", "cap", "Best elsewhere"));
        // one grid for the whole table (`.sr__grid`), each row on its columns by subgrid: the Here column is as
        // wide as its widest drawn cell, so a long price never paints into What (T435 FX-5)
        return h("div", "sr__grid", top, head, d.rows.map((x, i) => {
          const r = sellPickRow(x, null);
          return sellCut(r, i);
        }), moreLine("p", "sr__more", "below", 0));
      }));
    } else if (m.total || rows.length) {
      // stage CG2 part A2: while "Your goods" stands, the plan's figure gives way at 4.5, before any row (the design's
      // V4 draws the goods and the plan's table, and no figure)
      out.push(B("hero", "act__hero sellhero frame", { total: m.total, n: rows.length, from: m.prices_from, shared: shared }, (d) => {
        const parts = (d.total || "").split(" ");
        return (d.shared ? (n) => cut(n, 4.5) : (n) => n)(h("div", "", h("div", "fig fig--main", cap("The plan's sell list here"),
          h("p", "fig__line", h("b", "fig__num num", parts[0] || "–"), parts.length > 1 ? h("span", "fig__unit", parts.slice(1).join(" ")) : null),
          h("p", "fig__sub", d.n + (d.n === 1 ? " line" : " lines") + " at the plan's prices" + (d.from ? " · terminal prices " + d.from : "")))));
      }));
      out.push(B("rows", "selltab frame", shared ? { rows: rows, shared: true } : rows, (d) => {
        d = Array.isArray(d) ? d : d.rows;
        const head = h("div", "sr sr--head", h("span", "cap", "Commodity"), h("span", "cap sr__n", "SCU"), h("span", "cap sr__n", "Plan price"),
                       h("span", "cap sr__n", "Terminal"), h("span", "cap sr__n", "Value"));
        return h("div", "", head, d.map((x, i) => {
          const r = h("div", "sr",
            h("span", "sr__what", t("b", "", x.what), [x.quality ? "q" + x.quality : null, x.note].filter(Boolean).length
              ? t("span", "sr__note", [x.quality ? "quality " + x.quality : null, x.note].filter(Boolean).join(" · ")) : null),
            h("span", "sr__n num", x.scu || "–"), h("b", "sr__n sr__price num", x.price || "–"), h("span", "sr__n num", x.uex || "–"),
            h("span", "sr__n num", x.value || "–"));
          return sellCut(r, i);
        }), moreLine("p", "sr__more", "below", 0));
      }));
    } else if (picksOf(b) && !(b.plan && b.plan.loaded)) {
      // no plan loaded (told as Now tells it: the message's plan block) and a service with picks: nothing to
      // list here, and under it only the model's no-price-table line when it sends one (T435 FX-10, the user's words)
      out.push(emptyBlock("No sell list here", pkStr(m.prices_note)));
    } else {
      out.push(emptyBlock("Nothing to sell here", "The plan has no sell list for this place."));
    }
    const sold = m.sold || [];
    if (sold.length) {
      out.push(B("sold", "act__ref frame", { sold: sold, unv: m.unverified || [] }, (d) => cut(h("div", "", h("div", "ref", cap("Sold here this session"),
        d.sold.map((x) => h("p", "rrow", t("span", "rrow__at", x.text), h("span", "num", x.time || "")))),
        d.unv.map((x) => t("p", "ref__foot", x, 2))), 4)));
    }
    return out;
  }

  function vPreflight(m) {
    const out = [];
    // "off" (T207): joysticks.expected is empty; drawn in the waiting head's quiet colors, with the stick
    const verdict = m.verdict === "fail" ? "fail" : m.verdict === "pass" ? "pass" : m.verdict === "off" ? "off" : "waiting";
    out.push(B("head", "fail__head fail__head--" + verdict, { k: m.kicker, t: m.title, w: m.why, v: verdict }, (d) => h("div", "",
      icon(d.v === "fail" ? "stop" : d.v === "pass" ? "ok" : d.v === "off" ? "stick" : "clock", "fail__icon"),
      h("div", "fail__words", t("p", "fail__kicker", d.k || "Preflight"), t("h1", "fail__title", d.t || "", 2), d.w ? t("p", "fail__why", d.w, 3) : null))));
    if (m.note) out.push(B("note", "pfnote", m.note, (d) => h("p", "", icon("check"), t("span", "", d, 2))));
    // review T210 N1: the joysticks list in config.json was refused and the default stands in; a quiet
    // line in the note's style, with no icon (the model has `setting` only then)
    if (m.setting) out.push(B("setting", "pfnote", m.setting, (d) => h("p", "", t("span", "", d, 2))));
    const devs = m.devices || [];
    if (devs.length) {
      out.push(B("devs", "devs frame devs--" + verdict, devs, (d) => h("ol", "", d.map((x) => h("li", "dev dev--" + (x.mark === "bad" ? "bad" : x.mark === "ok" ? "ok" : "info"),
        t("span", "dev__slot", x.slot), h("span", "dev__name", t("b", "", x.name), t("small", "", x.role)),
        x.mark === "info" ? h("span", "dev__mark dev__mark--info", "Listed") : h("span", "dev__mark", icon(x.mark === "ok" ? "check" : "x"), x.mark_text || (x.mark === "ok" ? "Found" : "Missing")))))));
    }
    // T630 (DECISIONS VW-57): the Xbox controller, read live from Windows; a notice, never the verdict.
    // A list of its own, so the failure's tint never reaches it; "Not found" in the quiet dashed mark.
    const pad = m.gamepad;
    if (pad && typeof pad === "object" && typeof pad.name === "string" && typeof pad.detail === "string") {
      out.push(B("pad", "devs frame devs--pad", pad, (d) => h("ol", "", h("li", "dev dev--" + (d.mark === "ok" ? "ok" : "info"),
        t("span", "dev__slot", d.slot || "Gamepad"), h("span", "dev__name", t("b", "", d.name), t("small", "", d.detail, 2)),
        d.mark === "ok" ? h("span", "dev__mark", icon("check"), d.mark_text || "Found")
          : h("span", "dev__mark dev__mark--info", d.mark_text || "Not found")))));
    }
    if (m.do) out.push(B("do", "do", m.do, (d) => h("div", "", h("span", "do__k", "Do this"), t("p", "do__text", d, 3))));
    const notes = m.plan_notes || [];
    if (notes.length || m.profile) {
      out.push(B("notes", "pfnotes", { notes: notes, profile: m.profile }, (d) => cut(h("div", "",
        d.notes.length ? h("div", "pfnotes__list", cap("Before you fly"), d.notes.map((x) => h("p", "note", icon("warn"), t("span", "", x, 2)))) : null,
        d.profile ? h("p", "pfnotes__profile", icon("stick"), t("span", "", d.profile)) : null), 3)));
    }
    return out;
  }

  /* The idle view's "Last known" block (T539 stage K2: PLAN §5.8 part 5,
     the design's variant 2, the user's choice of Dec 9): what the dashboard last held when the game closed, each
     value with its own time ("As of 1:11 PM", "As of Dec 8, 8:03 PM"), so an old balance is never read
     as the current one. From the idle model's `last_known` (the model's `last` is the hello's since
     line), the payload's `last` object (dashboard/STATE.md). Taken as renderReadouts takes a value: a
     figure of RO_FIGURE's form, a percent of RO_PERCENT's, a time of 1 to RO_WORD_MAX characters, the
     ship's name of 1 to LK_NAME_MAX, a fill a number from 0 to 1, a tone "warn" or "bad" or none; a
     part with anything else is not drawn, and a block with neither a balance nor a ship is no block
     at all (the view as it was). The head's right side says "Cut short" with its time only when the
     recording was cut short. A balance over LK_LONG characters puts the block in one column
     (`lastk--long`): its column is max-content, never cut and never smaller. */
  const LK_NAME_MAX = 64;              // the ship's name: the reference table's names reach 42
  const LK_LONG = 11;                  // characters of a balance ("999,999,999") that still sit beside the ship
  function lkFuel(f) {
    if (!roObj(f)) return null;
    const text = roForm(f.text, RO_PERCENT), asOf = roWord(f.as_of);
    const fill = typeof f.fill === "number" && f.fill >= 0 && f.fill <= 1 ? f.fill : null;
    return text && asOf && fill !== null ? { text: text, fill: fill, tone: f.tone === "warn" || f.tone === "bad" ? f.tone : null, as_of: asOf } : null;
  }
  function lastKnown(x) {
    if (!roObj(x)) return null;
    let bal = null, ship = null;
    if (roObj(x.balance)) {
      const text = roForm(x.balance.text, RO_FIGURE), asOf = roWord(x.balance.as_of);
      if (text && asOf) bal = { text: text, as_of: asOf };
    }
    if (roObj(x.ship)) {
      const name = typeof x.ship.name === "string" && x.ship.name.length > 0 && x.ship.name.length <= LK_NAME_MAX ? x.ship.name : null;
      const asOf = roWord(x.ship.as_of);
      if (name && asOf) ship = { name: name, as_of: asOf, fuel: lkFuel(x.ship.fuel), qt: lkFuel(x.ship.qt_fuel) };
    }
    if (!bal && !ship) return null;
    // cut: null after a clean close; else the head's words ("Cut short", and its time when there is one)
    const cut = x.cut_short === true ? "Cut short" + (roWord(x.when_text) ? " " + x.when_text : "") : null;
    return { bal: bal, ship: ship, cut: cut, long: !!bal && bal.text.length > LK_LONG };
  }
  function drawLastKnown(d) {
    const row = (key, f) => f ? h("span", "lastk__row" + (f.tone === "warn" ? " lastk__row--warn" : f.tone === "bad" ? " lastk__row--bad" : ""),
      h("span", "lastk__k", key), meter(f.fill, "meter--live"), h("b", "lastk__v", f.text), h("span", "asof", "As of " + f.as_of)) : null;
    let ship = null;
    if (d.ship) {
      const name = h("b", "lastk__name", d.ship.name);
      name.title = d.ship.name;
      ship = h("div", "lastk__ship", name, h("span", "asof", "As of " + d.ship.as_of), row("H2", d.ship.fuel), row("QT", d.ship.qt));
    }
    const n = h("section", "",
      h("h2", "label", h("span", "cap", "Last known"), d.cut ? h("span", "asof lastk__when", icon("warn"), d.cut) : null),
      h("div", "lastk__body",
        d.bal ? h("div", "lastk__bal", h("p", "fig__line", h("b", "fig__num num", d.bal.text), h("span", "fig__unit", "aUEC")),
                  h("p", "asof", "As of " + d.bal.as_of)) : null,
        ship));
    n.setAttribute("aria-label", "Last known");
    return n;
  }

  /* Idle's fleet block (stage AC3 part L, ruling U124): where each ship of
     the fleet was last seen, from the idle model's `fleet` (dashboard/STATE.md), between "Last known" and the bottom
     row. The head "Fleet" and its words; a row is its mark by `state` ("retrieved" the check, "destroyed" the x, any
     other word the ship; the mark's title "Retrieved", "Destroyed" or "Seen"), the ship (one line) and the model's
     text, which wraps onto a second line and is never cut (the time is its end; whole in the title). No row is toned.
     Rows past FLEET_FOLD give way at 3.5 (before "Last session" at 3), and rows 2 and 3 at 2.5, after it: in a frame
     where Idle still does not fit they fold too (the user's choice of Dec 10, 7:36 PM: the longest "Last known" with
     the plan's next step scrolled 15 px at L-on). The last first, counted on "+N more" with the model's `more`. The head
     and the first row never give way. A row without a ship or a text is not drawn, and a block with no row is no
     block (the view as it was). */
  const FLEET_KEEP = 1;                // the head and the first row never give way
  const FLEET_FOLD = 3;                // rows 2 and 3 give way last (2.5, under "Last session"); rows past them first (3.5)
  const FLEET_MARK = Object.freeze({ retrieved: ["check", "Retrieved"], destroyed: ["x", "Destroyed"], seen: ["ship", "Seen"] });
  function fleetOf(x) {
    if (!x || typeof x !== "object" || !Array.isArray(x.rows)) return null;
    const rows = x.rows.filter((r) => r && typeof r === "object" && pkStr(r.ship) && pkStr(r.text))
      .map((r) => ({ ship: r.ship, text: r.text, state: r.state === "retrieved" || r.state === "destroyed" ? r.state : "seen" }));
    return rows.length ? { rows: rows, more: num(x.more) && x.more >= 1 ? Math.floor(x.more) : 0 } : null;
  }
  function drawFleet(d) {
    const more = moreLine("p", "fleet__more", "below", d.more);
    more.dataset.word = "";            // the design's form: "+2 more"
    writeMoreOne(more);
    const n = h("section", "",
      h("h2", "label", h("span", "cap", "Fleet"), h("span", "asof", "The last the log saw of each ship")),
      h("ul", "fleet__rows", d.rows.map((r, i) => {
        const mk = FLEET_MARK[r.state];
        const mark = h("span", "fleet__m", icon(mk[0]));
        mark.title = mk[1];
        const row = h("li", "fleet__row fleet__row--" + r.state, mark, t("b", "fleet__ship", r.ship, 1), t("span", "fleet__t", r.text, 2));
        return i < FLEET_KEEP ? row : countRow(row, i < FLEET_FOLD ? 2.5 : 3.5);
      })),
      more);
    n.setAttribute("aria-label", "Fleet");
    return n;
  }

  function vIdle(m) {
    const out = [];
    // the line under the title: the last session, or with none yet what to do (`do`, T1210)
    out.push(B("hello", "idle__hello", { t: m.title, l: m.last || m.do }, (d) => h("div", "", t("h1", "idle__state", d.t || "Nothing running"), d.l ? t("p", "idle__since", d.l) : null)));
    const facts = m.facts || [];
    if (facts.length) {
      // a label on two lines where its fifth of a portrait view is too narrow ("aUEC from sales", T221)
      out.push(B("facts", "facts figs frame", facts, (d) => h("div", "", d.map((x) => h("div", "fig", h("p", "fig__line", h("b", "fig__num num", x.value)), t("p", "fig__sub", x.label, 2))))));
    }
    // the last known values, after the facts and before the bottom row, which keeps margin-top: auto
    const known = lastKnown(m.last_known);
    if (known) out.push(B("last", "lastk frame" + (known.long ? " lastk--long" : ""), known, drawLastKnown));
    // stage AC3 part L: the fleet block; while it is drawn, "Last session" leaves out its "Ships" entry (the user's
    // answer of Dec 10, option A); with no block the entry is drawn as before
    const fleet = fleetOf(m.fleet);
    if (fleet) out.push(B("fleet", "fleet frame", fleet, drawFleet));
    const lists = (m.lists || []).filter((x) => !(fleet && x && x.label === "Ships"));
    if (m.next || (m.notes || []).length || lists.length) {
      out.push(B("bottom", "idle__bottom", { next: m.next, notes: m.notes || [], lists: lists }, (d) => {
        const row = h("div", "");
        if (d.next || d.notes.length) {
          row.appendChild(h("div", "idle__next", cap("The plan's next step"), d.next ? lead("p", "next", d.next, "sentence", 3) : h("p", "idle__none", "The plan names no next step."),
            d.notes.map((x) => countRow(h("p", "note", icon("warn"), t("span", "", x, 2)), 4)),
            d.notes.length ? moreLine("p", "note__more", "below", 0) : null));
        }
        if (d.lists.length) {
          // stage P5: the picks' line ("Picked") on two lines, the first of the list to give way (5, over the notes' 4)
          row.appendChild(cut(h("div", "idle__last frame", cap("Last session"), h("ul", "list", d.lists.map((x) => {
            const li = h("li", x.ok ? "list--ok" : "", h("b", "", x.label), h("span", "", x.ok ? icon("ok") : null, t("span", "", x.text, x.label === "Picked" ? 2 : 3)));
            return x.label === "Picked" ? fresh(li, 5) : li;
          }))), 3));
        }
        return row;
      }));
    }
    return out;
  }

  // ================================================================ the rig reference
  /* The MOZA stick and throttle, every control with its job beside the manufacturer's numbered
     diagrams, read from /rig/rig.json: schema 2, written with the diagram PNGs
     by tools/regen_cards.py (dashboard/web/rig/). Eight pages, one per piece of hardware, plus
     Find; a mode filter (all, flight, mining, salvage) decides which job each control shows.

     It is operated with the mouse, so it lives outside the block system: one block whose node is
     built once and kept, so the page, the filter and the open row survive a trip back to Live.
     Nothing here runs on the one-second tick or before the section is first opened: rig.json is
     fetched then, and a diagram's image only when a page that shows it is drawn. A click or a
     typed letter redraws the section's head and body; pointing only toggles classes; one
     ResizeObserver refits the diagram (an arriving alert shrinks it). Every text from the file is
     set as text. The page draws its own numbers over the art's marks, where `discs` puts them. */

  // choices, one line each
  const RIG_FILTERS = [["all", "All"], ["flight", "Flight"], ["mining", "Mining"], ["salvage", "Salvage"]];
  const RIG_MODE_ON_OPEN = "every";    // the filter takes the live views' mode every time the reference opens ("first": the first time only)
  const RIG_UNKNOWN = "keep";          // a control the docs say nothing about in a mode is drawn as keeping its job ("none": as doing nothing)
  const RIG_FEED_LINES = "1";          // event lines kept under the open reference: "0", "1" or "all"
  const RIG_SHOW_UNBOUND = true;       // unbound controls drawn dim on the diagram (false: left off it)
  const RIG_WHEN = true;               // a mark's date, small beside it (since T221 only Trial is drawn, which has none)
  const RIG_ARROWS = true;             // "Right hat up" written "Right hat ↑"
  const RIG_NOTES = true;              // a page's notes, under the diagram or the rows, where they fit
  const RIG_FIND_BOX = true;           // Find has a text box (every control is reachable by clicks too)
  const RIG_FIND_LEAD = true;          // Find opens with the controls the current filter changes
  const RIG_TAB_NAMES = { dials: "Dials" };   // tab names shorter than the file's title
  const RIG_ROWS_GROW = 160;           // px the rows column may take from the diagram beside it when its rows do not fit (0: never)
  const RIG_ROWS_MIN = 400;            // px the rows column beside the diagram may narrow to, to keep the diagram at its floor
  const RIG_STACK_GAIN = 1.1;          // the diagram above its rows when that draws it this much larger, every row in sight (terminal on)
  const RIG_FITTED = ["flight", "mining", "salvage"];   // the filters a page's layout is decided under, one layout for all
  // The floor, the smallest scale a diagram is drawn at: RIG_ART_MIN and the
  // scale at which the numbers the page draws keep apart (the file's scale_18 no longer counts: the
  // page draws its own discs, never under RIG_DISC_MIN, over the art's):
  const RIG_ART_MIN = 1;
  const RIG_DISC_GAP = 14;             // px between two bound round numbers (the art's arrows stay in sight)
  const RIG_DISC_GAP_LEAST = 8;        // ...given way to, and no further, where holding 14 would put rows out of sight beside the diagram
  const RIG_BOX_GAP = 3;               // px between two bound numbers when one is a box (switch positions sit side by side)
  const RIG_UNBOUND_GAP = 2;           // px between an unbound number and any other: never touching, never more
  const RIG_DISC_MIN = 30;             // px: a number the page draws is never in a smaller disc (18 px digits)
  const RIG_BOX_MIN = 28;              // px: the same for a switch position, which the art draws as a box
  // status -> icon, word, what it means (rig.json's own meaning replaces the third when it has one).
  // Trial alone, a fact about the profile: the file's flown and unverified (and a flight report's date,
  // `status_when`) are not drawn, the user's choice of Dec 3 (T221, DECISIONS VW-10).
  const RIG_MARKS = {
    trial: ["tri", "Trial", "The docs call this binding a trial"],
  };
  const rigMeaning = {};               // status -> the file's meaning (`_meta.status`), its first clause

  const RIG_ARROW = { up: "↑", down: "↓", left: "←", right: "→" };
  const RIG_IMAGE = /^[a-z0-9_]{1,48}\.png$/;     // the names the service serves under /rig/
  // root: the section's node; api: the mounted section; shown: drawn since the view last changed;
  // opened: opened once; mode: the filter to start on when the file arrives; heard: what the last
  // message said of the actions list and the running game's build (rigHear)
  const rig = { root: null, api: null, loading: null, shown: false, opened: false, mode: null,
                heard: { block: null, version: "" } };

  function vReference(m) {
    const root = rig.root || (rig.root = h("div", "rig"));
    rigHear();
    if (!rig.shown) {
      rig.shown = true;
      rigOpen(m && m.mode);
    }
    return [B("ref", "", null, () => root)];
  }

  /* How the section hears of a message: vReference is called on every message while
     the reference is the view, and `payload` is that message. The service's word on the actions
     list (`service.actions`, STATE.md) and the running game's build (`state.session.version`) are
     read here and handed to the mounted section, which redraws its source line and notices, or
     fetches the list again when its `rev` went up. Nothing else calls it: not render(), not the
     tick. A block of a shape the page does not know is no block
     (an older service). */
  function rigHear() {
    const o = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : null);
    const p = o(payload), svc = o(p && p.service), st = o(p && p.state), se = o(st && st.session);
    const a = o(svc && svc.actions);
    const known = a && ACT_SVC.indexOf(a.state) >= 0;
    rig.heard = {
      block: known ? { state: a.state, rev: num(a.rev) ? a.rev : null, list: a.has_list !== false,
                       reason: typeof a.reason === "string" ? a.reason : "" } : null,
      version: se && typeof se.version === "string" ? se.version.trim() : "",
    };
    if (rig.api) rig.api.hear(rig.heard);
  }

  function rigOpen(mode) {
    const want = (RIG_MODE_ON_OPEN === "every" || !rig.opened) && RIG_FILTERS.some((f) => f[0] === mode) ? mode : null;
    rig.opened = true;
    if (rig.api) {
      if (want) rig.api.set({ mode: want });
      return;
    }
    if (want) rig.mode = want;
    if (!rig.loading) rigLoad();
  }

  function rigLoad() {
    const root = rig.root;
    root.textContent = "";
    root.appendChild(h("p", "rig__wait", "Loading the rig reference…"));
    rig.loading = fetch("/rig/rig.json", { cache: "no-cache" })
      .then((r) => {
        if (!r.ok) throw new Error("the service answered " + r.status);
        return r.json();
      })
      .then((json) => {
        rig.api = rigMount(root, rigModel(json), rig.mode || "flight");
      })
      .catch((err) => {
        rig.loading = null;
        root.textContent = "";
        const again = h("button", "pbtn", "Try again");
        again.type = "button";
        again.addEventListener("click", rigLoad);
        root.appendChild(h("div", "rig__fail frame", h("p", "rig__fail-t", "The rig reference could not be loaded"),
                           h("p", "rig__fail-sub", String((err && err.message) || err)), again));
      });
  }

  /* rig.json -> the model the section draws. A plain read of schema 2 (dashboard/RIG.md):
       model  {modes [{id, name, detent}], modeName {id: name}, live {filter: [mode id]},
               pages [page], rows [row] (in card order), total, lost (rows no page holds)}
       page   {id, device, devName, title, tab, caption, image, w, h, notes, numbers,
               rows [row with buttons], axes [row without], floor, least (the diagram's floors: fit())}
       row    {id, label, nums, text, where, group, unbound, status, when, modes {mode: primary |
               variant | none | unknown}, variants [{mode, text, status, when}], jobs [{press, text,
               modes {mode: live | none | unknown}, status, when}], discs [{n, word, x, y, w, h, box}],
               page, brk (a new control starts here)} */
  function rigModel(json) {
    const meta = json && json._meta;
    if (!meta || meta.schema !== 2) {
      throw new Error("this page reads rig.json schema 2, and the file is schema " + (meta && num(meta.schema) ? meta.schema : "unknown"));
    }
    const str = (x) => (typeof x === "string" ? x : "");
    const list = (x) => (Array.isArray(x) ? x : []);
    const mark = (s) => (RIG_MARKS[s] ? s : null);
    // What each mark means, in the file's own words: the clause before its first ":" or ";"
    // (the rest says where the docs record it), at most 160 characters; else the page's own.
    const said = meta.status && typeof meta.status === "object" ? meta.status : {};
    for (const k of Object.keys(RIG_MARKS)) {
      const first = str(said[k]).split(/[:;]/)[0].trim();
      if (first && first.length <= 160) rigMeaning[k] = first;
      else delete rigMeaning[k];
    }
    const modes = list(json.modes).map((m) => ({ id: str(m.id), name: str(m.name),
                                                 detent: m.knob && num(m.knob.detent) ? m.knob.detent : null }));
    const modeName = {};
    for (const m of modes) modeName[m.id] = m.name;
    const live = {};
    for (const [f] of RIG_FILTERS) {
      if (f !== "all") live[f] = list(json.live_modes && json.live_modes[f]).filter((id) => modeName[id]);
    }
    const byId = new Map();
    for (const r of list(json.rows)) {
      byId.set(str(r.id), {
        id: str(r.id), label: str(r.label), nums: list(r.buttons).filter(num), text: str(r.text), where: str(r.where),
        group: str(r.group), unbound: r.unbound === true, status: mark(r.status), when: str(r.status_when) || null,
        modes: r.modes && typeof r.modes === "object" ? r.modes : {},
        variants: list(r.variants).map((v) => ({ mode: str(v.mode), text: str(v.text), status: mark(v.status), when: str(v.status_when) || null })),
        jobs: list(r.jobs).map((j) => ({ press: str(j.press), text: str(j.text), modes: j.modes && typeof j.modes === "object" ? j.modes : {},
                                         status: mark(j.status), when: str(j.status_when) || null,
                                         actions: list(j.actions).map(str) })),
        // the profile's actions on the control, each with the part of the row it is (primary or a mode): the Actions list's marks
        acts: list(r.actions).filter((a) => a && typeof a === "object").map((a) => ({ part: str(a.part), map: str(a.map), action: str(a.action) })),
        discs: list(r.discs).filter((d) => num(d.x) && num(d.y)).map((d) => ({
          n: num(d.n) ? d.n : null, word: str(d.word), x: d.x, y: d.y, w: num(d.w) ? d.w : 16, h: num(d.h) ? d.h : 16, box: d.box === true })),
        view: str(r.view), page: null, brk: false,
      });
    }
    const devName = {};
    for (const d of list(json.devices)) devName[str(d.id)] = str(d.name);
    const pages = list(json.views).map((v) => {
      const own = list(v.rows).map((id) => byId.get(id)).filter((r) => r && r.view === v.id && !r.page);
      const p = { id: str(v.id), device: str(v.device), devName: devName[v.device] || str(v.device), title: str(v.title),
                  tab: RIG_TAB_NAMES[v.id] || str(v.title), caption: str(v.caption),
                  image: RIG_IMAGE.test(str(v.image)) ? v.image : null, w: num(v.w) ? v.w : 0, h: num(v.h) ? v.h : 0,
                  notes: list(v.notes).map(str).filter(Boolean),
                  rows: own.filter((r) => r.nums.length), axes: own.filter((r) => !r.nums.length) };
      for (const r of own) r.page = p;
      for (const rows of [p.rows, p.axes]) rows.forEach((r, i) => { r.brk = i > 0 && r.group !== rows[i - 1].group; });
      // the smallest scale at which every two numbers keep their gap (bound ones only set it beyond
      // RIG_UNBOUND_GAP); an axis word has no number and sets nothing. `least`: the same with two
      // bound round numbers at RIG_DISC_GAP_LEAST, what the floor gives way to (fit())
      const marks = [];
      for (const r of own) for (const d of r.discs) if (d.n !== null) marks.push({ d: d, bound: !r.unbound });
      let apart = 0, least = 0;
      marks.forEach((a, i) => {
        for (const b of marks.slice(i + 1)) {
          const both = a.bound && b.bound, box = a.d.box || b.d.box;
          apart = Math.max(apart, rigApart(a.d, b.d, both ? (box ? RIG_BOX_GAP : RIG_DISC_GAP) : RIG_UNBOUND_GAP));
          least = Math.max(least, rigApart(a.d, b.d, both ? (box ? RIG_BOX_GAP : RIG_DISC_GAP_LEAST) : RIG_UNBOUND_GAP));
        }
      });
      p.floor = Math.max(RIG_ART_MIN, apart);
      p.least = Math.max(RIG_ART_MIN, least);
      const nums = rigRanges(list(v.buttons));
      p.numbers = p.axes.length ? (nums ? nums + " + axes" : "axes") : nums;
      return p;
    }).filter((p) => p.id);
    const rows = [];
    for (const r of byId.values()) if (r.page) rows.push(r);
    return { modes: modes, modeName: modeName, live: live, pages: pages, rows: rows, total: rows.length,
             lost: byId.size - rows.length, devName: devName };
  }

  /* A number's mark as fit() draws it at scale s, [w, h] in px: a box for a switch position, else a
     disc, never under RIG_BOX_MIN / RIG_DISC_MIN, a little over the art's own. `upper`: its largest
     drawn size (fit() rounds), for the floor. */
  function rigMarkSize(d, s, upper) {
    const side = (v, min) => Math.max(min, upper ? v * s + 2.5 : Math.round(v * s) + 2);
    if (d.box) return [side(d.w, RIG_BOX_MIN), side(d.h, RIG_BOX_MIN)];
    const w = side(Math.max(d.w, d.h), RIG_DISC_MIN);
    return [w, w];
  }
  /* The px between two marks at scale s: between two discs, along the line of their centers; with a
     box, between their boxes (the larger of the two axes' gaps; negative: they overlap). */
  function rigGap(a, b, s, upper) {
    const [aw, ah] = rigMarkSize(a, s, upper), [bw, bh] = rigMarkSize(b, s, upper);
    if (a.box || b.box) return Math.max(Math.abs(a.x - b.x) * s - (aw + bw) / 2, Math.abs(a.y - b.y) * s - (ah + bh) / 2);
    return Math.hypot(a.x - b.x, a.y - b.y) * s - aw / 2 - bw / 2;
  }
  /* The smallest scale at which two marks keep `gap` px apart, at their largest drawn size (so the
     gap only grows with the scale while the art's own marks do not touch). */
  function rigApart(a, b, gap) {
    let lo = 0.05, hi = 8;
    if (rigGap(a, b, hi, true) < gap) return hi;
    for (let i = 0; i < 40; i++) {
      const m = (lo + hi) / 2;
      if (rigGap(a, b, m, true) >= gap) hi = m;
      else lo = m;
    }
    return hi;
  }
  /* How a page is laid out in the terminal-on shape (the lead's Q-C as amended after
     review T148): above its rows when, every row in sight under each filter (`ss`: the stacked
     scale under each of RIG_FITTED, the rows at their own height), stacking draws the diagram
     RIG_STACK_GAIN times larger than beside under its best filter and no smaller under its worst;
     else beside, when that holds its floor (p.least where it gave way); else above its rows when
     that holds the floor; else the section scrolls. Rows in sight outrank size (T151): when beside
     leaves rows out of sight (beside.all false) and above holds its floor, above, gain or not.
     beside: {s, gave, all}. Pure. */
  function rigChoose(floor, least, beside, ss) {
    const holds = (s, f) => s >= f - 0.0005;
    const worst = Math.min(...ss), best = Math.max(...ss);
    const sideOk = holds(beside.s, beside.gave ? least : floor);
    if (holds(worst, floor) && (beside.all === false || worst >= beside.s && best >= RIG_STACK_GAIN * beside.s || !sideOk)) return "stacked";
    return sideOk ? "beside" : "scroll";
  }

  function rigRanges(nums) {             // [1, 3, 4, 6, 22, 23, 24] -> "1 · 3–4 · 6 · 22–24"
    const xs = nums.filter(num).sort((a, b) => a - b);
    const out = [];
    for (let i = 0; i < xs.length;) {
      let j = i;
      while (j + 1 < xs.length && xs[j + 1] === xs[j] + 1) j++;
      out.push(j > i ? xs[i] + "–" + xs[j] : String(xs[i]));
      i = j + 1;
    }
    return out.join(" · ");
  }
  const rigDashes = (s) => s.replace(/(\d)-(\d)/g, "$1–$2");
  const rigWhere = (s) => (RIG_ARROWS && s.indexOf("/") < 0 ? s.replace(/ (up|down|left|right)$/i, (x, d) => " " + RIG_ARROW[d.toLowerCase()]) : s);
  const rigActs = (state) => state === "primary" || state === "variant";
  const rigNames = (ids, M) => ids.map((id) => M.modeName[id] || id).join(", ");
  function rigWhen(when) {               // "2026-11-26" -> "Nov 26"; other wording as it is
    return /^\d{4}-\d{2}-\d{2}$/.test(when) ? dateWords(when) : when;
  }

  /* What one control does under a filter (the reading rule in RIG.md, "Reading a page filter").
       kind  change   the filter's mode gives it another job (cyan)
             own      a job of the filter's mode only, such as the jettison key under Mining (cyan)
             keep     it keeps its job (white); also a control whose mode the docs do not know
             none     nothing on it acts there (gray)
             all      the All filter: the printed card
             unbound  nothing is bound to it
       text, status, when: the job shown; tag: a mode's name beside it (under Flight, a control
       live in missile or scan mode only; a gray control's own modes); subs: more lines (the
       filter's other modes' jobs, a tap or hold half that does nothing there). */
  function rigJob(r, f, M) {
    const o = { kind: "all", text: r.text, status: r.status, when: r.when, tag: null, subs: [] };
    if (r.unbound) {
      o.kind = "unbound";
      return o;
    }
    const home = r.modes.combat === "primary";
    const primaries = M.modes.filter((m) => r.modes[m.id] === "primary").map((m) => m.id);
    if (f === "all") {
      if (!home && primaries.length) o.tag = rigNames(primaries, M);
      for (const v of r.variants) o.subs.push({ tag: M.modeName[v.mode] || v.mode, text: v.text, status: v.status, when: v.when });
      return o;
    }
    const L = M.live[f] || [];
    const m = L.find((id) => rigActs(r.modes[id]));
    if (m) {
      const v = r.modes[m] === "variant" ? r.variants.find((x) => x.mode === m) : null;
      if (v) Object.assign(o, { kind: "change", text: v.text, status: v.status, when: v.when });
      else o.kind = home || f === "flight" ? "keep" : "own";
      if (m !== L[0]) o.tag = M.modeName[m] || m;
      for (const x of r.variants) {
        if (x.mode !== m && L.indexOf(x.mode) >= 0) o.subs.push({ tag: M.modeName[x.mode] || x.mode, text: x.text, status: x.status, when: x.when });
      }
    } else if (L.some((id) => r.modes[id] === "unknown")) {
      o.kind = RIG_UNKNOWN === "none" ? "none" : "keep";
    } else {
      o.kind = "none";
      const acts = M.modes.filter((x) => rigActs(r.modes[x.id])).map((x) => x.id);
      if (!home && acts.length) o.tag = rigNames(acts, M) + (acts.length === 1 ? " only" : "");
    }
    if (o.kind !== "none") {
      const name = (RIG_FILTERS.find((x) => x[0] === f) || [f, f])[1].toLowerCase();
      for (const j of r.jobs) {
        if (L.length && L.every((id) => j.modes[id] === "none")) {
          o.subs.push({ tag: j.press, text: j.text, off: "not in " + name + " mode" });
        }
      }
    }
    return o;
  }

  /* An opened row: its job in every mode, modes with the same job on one line, then each half of a
     tap / hold key. */
  function rigEvery(r, M) {
    if (r.unbound) return [{ tag: "Every mode", text: "Nothing is bound to it", quiet: true }];
    const groups = [];
    for (const m of M.modes) {
      const s = r.modes[m.id];
      const v = s === "variant" ? r.variants.find((x) => x.mode === m.id) : null;
      const key = v ? "v:" + v.text : s === "primary" ? "p" : s === "none" ? "none" : "unknown";
      let g = groups.find((x) => x.key === key);
      if (!g) {
        g = { key: key, ids: [] };
        if (v) Object.assign(g, { text: v.text, status: v.status, when: v.when });
        else if (key === "p") Object.assign(g, { text: r.text, status: r.jobs.length ? null : r.status, when: r.jobs.length ? null : r.when });
        else Object.assign(g, { text: key === "none" ? "Nothing" : "Not known: the docs do not say", quiet: true });
        groups.push(g);
      }
      g.ids.push(m.id);
    }
    const lines = groups.map((g) => ({ tag: g.ids.length === M.modes.length ? "Every mode" : rigNames(g.ids, M),
                                       text: g.text, status: g.status, when: g.when, quiet: !!g.quiet }));
    for (const j of r.jobs) {
      const none = M.modes.filter((m) => j.modes[m.id] === "none").map((m) => m.id);
      const unknown = M.modes.filter((m) => j.modes[m.id] === "unknown").map((m) => m.id);
      const note = [none.length ? "not in " + rigNames(none, M) : "",
                    unknown.length ? (unknown.length === M.modes.length ? "modes not known" : rigNames(unknown, M) + " not known") : ""]
        .filter(Boolean).join("; ");
      lines.push({ tag: j.press, text: j.text, status: j.status, when: j.when, off: note });
    }
    return lines;
  }

  /* A status mark: the icon (with its word in the key). `when` beside it: a date in a row's own
     line ("Nov 26"), longer wording ("June 2026, Alpha 4.8") only in an opened row (`full`). */
  function rigMark(status, when, word, full) {
    const m = RIG_MARKS[status];
    if (!m) return null;
    const s = h("span", "rmk rmk--" + status + (word ? "" : " rmk--bare"), icon(m[0]));
    s.title = (rigMeaning[status] || m[2]) + (when ? " (" + when + ")" : "");
    if (word) s.append(m[1]);
    else s.appendChild(h("span", "sw__sr", m[1]));
    if (when && RIG_WHEN && !word && (full || /^\d{4}-\d{2}-\d{2}$/.test(when))) s.appendChild(h("span", "rmk__when num", rigWhen(when)));
    return s;
  }
  function rigButton(cls, text) {
    const b = h("button", cls, text);
    b.type = "button";
    return b;
  }

  /* One row: the number as the diagram prints it, the job, where the control is, a mark; then
     more lines (other modes, every mode when opened). `line` (a part's page): under
     Mining or Salvage a row that does nothing there leaves out its place and its mode's name, its
     job on one line where it fits and on more lines where it does not, never cut (plan T395,
     DECISIONS RG-7), its title the job; opened, it shows them again. */
  function rigRow(r, f, M, opened, every, line) {
    const o = rigJob(r, f, M);
    const kind = o.kind === "change" || o.kind === "own" ? " rr--em" : o.kind === "none" ? " rr--quiet" : "";
    const short = !!line && !opened && o.kind === "none" && (f === "mining" || f === "salvage");
    const li = h("li", "rr" + kind + (short ? " rr--line" : "") + (r.unbound ? " rr--unbound" : "") + (opened ? " rr--sel" : "") +
                       (r.brk ? " rr--brk" : ""));
    li.dataset.key = r.id;
    li.appendChild(h("b", "rr__n" + (/^\d{1,2}$/.test(r.label) ? "" : " rr__n--wide"), rigDashes(r.label)));
    const shown = rigWhere(r.where);
    const where = r.where && !short ? h("span", "rr__h" + (/[↑↓←→]$/.test(shown) ? " rr__h--dir" : ""), shown) : null;   // never cut; a direction never breaks
    if (where) where.title = r.where;                  // the place in words, under the pointer
    const job = h("span", "rr__f", o.text);
    if (short) job.title = o.text;
    li.appendChild(h("div", "rr__l", job, o.tag && !short ? h("span", "rr__tag", o.tag) : null, where));
    const all = opened || every;
    const mk = rigMark(o.status, o.when, false, false);
    if (mk) li.appendChild(mk);
    const subs = all ? rigEvery(r, M) : o.subs;
    for (const [i, s] of subs.entries()) {
      li.appendChild(h("div", "rr__v" + (s.quiet ? " rr__v--quiet" : "") + (all && i === 0 ? " rr__v--first" : ""),
                       h("span", "rr__t", s.tag), h("span", "rr__vt", s.text), s.off ? h("span", "rr__off", s.off) : null));
      const vm = rigMark(s.status, s.when, false, all);
      if (vm) li.appendChild(vm);
    }
    return li;
  }
  function rigList(rows, f, M, sel, every, line) {
    const ol = h("ol", "rr-list" + (rows.length > 11 ? " rr-list--long" : "") +
                       (rows.some((r) => !/^\d{1,2}$/.test(r.label)) ? " rr-list--wide" : ""));
    for (const r of rows) ol.appendChild(rigRow(r, f, M, sel === r.id, every, line));
    return ol;
  }

  /* Find: every row a phrase or every word matches. A number is a button number (58 finds 57-59);
     words match the job, where, the control, the page and every mode's wording. */
  function rigHay(r, M) {
    return [r.label, r.text, r.where, r.group, r.page.title, r.page.tab, r.page.devName]
      .concat(r.variants.map((v) => (M.modeName[v.mode] || v.mode) + " " + v.text), r.jobs.map((j) => j.press + " " + j.text))
      .join(" ").toLowerCase();
  }
  function rigSearch(rows, q, M) {
    const tokens = q.toLowerCase().split(/\s+/).filter(Boolean);
    if (!tokens.length) return rows;
    const phrase = tokens.join(" ");
    if (tokens.length > 1) {
      const exact = rows.filter((r) => rigHay(r, M).indexOf(phrase) >= 0);
      if (exact.length) return exact;
    }
    return rows.filter((r) => {
      const hay = rigHay(r, M);
      return tokens.every((x) => (/^\d+$/.test(x) ? r.nums.indexOf(parseInt(x, 10)) >= 0 : hay.indexOf(x) >= 0));
    });
  }
  /* The rows a filter brings to the front: those it changes; under Flight, those that act in
     missile or scan mode only or change job there. */
  function rigLeads(r, f, M) {
    const o = rigJob(r, f, M);
    if (f === "flight") return !!o.tag && o.kind !== "none" || o.subs.some((s) => !s.off);
    return o.kind === "change" || o.kind === "own";
  }

  /* ---- the game's actions: Find's second list (stage C1)
     /rig/actions.json, schema 1 (dashboard/RIG.md, "actions.json"), written into the service's data
     folder by `tools/gamedata.py actions`: every action of the game, bound on the rig or not, in
     the game's own groups. Fetched the first time the Actions list or the bridge from Controls
     needs it, never before and never on the tick. The page draws the file's `room`; it computes
     none. Every text from the file goes in as a text node. */
  const ACT_RETRY_MS = 600;            // a failed first fetch is tried once more after this (the service may be replacing the list: review T047)
  const ACT_BRIDGE_ROWS = 8;           // the bridge from Controls shows at most this many actions
  const ACT_KEYS = [["all", "All"], ["bound", "Bound"], ["unbound", "Not bound"], ["stock", "Game default live"],
                    ["cleared", "Cleared"], ["new", "New in this build"]];   // "New" only when the list has a new action
  const ACT_ORDER = { ship: ["bound", "unbound", "stock", "cleared"], off: ["cleared", "stock", "unbound"] };   // a group's sections
  const ACT_SECTION = { bound: "Bound", unbound: "Not bound", stock: "Game default still live", cleared: "Game default cleared" };
  const ACT_EMPTY = { bound: "bound", unbound: "not bound", stock: "a game default still live", cleared: "cleared", new: "new in this build" };
  const ACT_STATES = ["bound", "unbound", "stock", "cleared"];
  const ACT_SCOPES = ["ship", "seat", "new", "off"];
  const ACT_OFF_ROOM = "Not looked for. The rig is used only in ships; this group is played on the gamepad.";
  const ACT_NUMBERS = ["no", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine"];
  // the bridge from Controls into Actions shows every match: key All, no entry clicked (review T064, F1)
  const ACT_BRIDGED = Object.freeze({ list: "actions", key: "all", qgrp: null });
  /* The list's states (stage C2): what the service says of it (`service.actions`,
     STATE.md) and what the page says for each word. A word the page does not know is the reader's
     own failure: its sentence is `error`'s. The page cannot start the step, so no state offers a
     button for it; only a fetch that failed has Try again. */
  const ACT_SVC = ["checking", "building", "ready", "failed"];
  const ACT_REASON = new Map([
    ["no-game", "Data.p4k was not found"],
    ["no-zstd", "Python has no zstd decoder (install the zstandard package)"],
    ["no-rig", "the rig reference's data is missing or of another version"],
    ["no-profile", "MOZA.xml could not be read"],
    ["no-builder", "tools/gamedata.py was not found"],
    ["busy", "the game's files were being changed while they were read (a patch, perhaps)"],
    ["timeout", "reading the game's files took longer than 30 seconds and was given up"],
    ["error", "the reader failed; the service's log has the detail"],
  ]);
  const ACT_NEXT_START = "It is tried again when the dashboard's service next starts.";
  const ACT_GONE_TIP = 40;             // the labels a "Gone since" line names in its tooltip, at most

  /* actions.json -> what the list draws. Rows of rig.json are looked up in the rig's model M: an id
     the rig does not have is left out (a bound action then shows its input).
       model  {groups [group], parts {1, 2, 3: [group]}, all [action], meta {build, generated, source,
               activation}, total {listed, bound, unbound, stock, cleared, new}}
       group  {id, name, sub (its internal name, when another group shares its name), unnamed, scope,
               part (1 in a ship, 2 other seats and cameras and new ones, 3 the gamepad's), modes
               {live, dead, unknown} or null, room, actions, n (counts as listed)}
       action {key, g, id, label, desc, act, press, analog, keys {kb, mouse, pad, js}, state, input,
               mode, row (a rig row or null), with, slot, isNew, hidden, dup (its label repeats in its
               group), hay} */
  function actModel(json, M) {
    const meta = json && json._meta;
    if (!meta || meta.schema !== 1 || !Array.isArray(json.groups)) {
      throw new Error("this page reads actions.json schema 1, and the file is schema " + (meta && num(meta.schema) ? meta.schema : "unknown"));
    }
    const str = (x) => (typeof x === "string" ? x : "");
    const list = (x) => (Array.isArray(x) ? x : []);
    const obj = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : null);
    const rowById = new Map(M.rows.map((r) => [r.id, r]));
    // every lookup by a name from the file is a Map or an own property: a group, an action or a mode
    // named "constructor" or "__proto__" is a name like any other (review T064, F4)
    const ids = (x) => list(x).map(str).filter((id) => Object.prototype.hasOwnProperty.call(M.modeName, id));
    const side = (s) => ({ free: list(s && s.free).map((id) => rowById.get(str(id))).filter(Boolean),
                           maybe: list(s && s.maybe).map((m) => ({ row: rowById.get(str(m && m.row)), modes: ids(m && m.modes) }))
                             .filter((m) => m.row) });
    const groups = [];
    for (const g of list(json.groups)) {
      if (!obj(g) || !str(g.id)) continue;
      const scope = ACT_SCOPES.indexOf(g.scope) >= 0 ? g.scope : "new";
      const md = obj(g.modes), rm = obj(g.room);
      const G = { id: str(g.id), name: str(g.name) || str(g.id), sub: "", unnamed: g.unnamed === true, scope: scope,
                  part: scope === "ship" ? 1 : scope === "off" ? 3 : 2,
                  modes: md ? { live: ids(md.live), dead: ids(md.dead), unknown: ids(md.unknown) } : null,
                  room: rm ? { known: rm.known === true, buttons: side(obj(rm.buttons)), axes: side(obj(rm.axes)) } : null,
                  actions: [], n: null };
      for (const a of list(g.actions)) {
        if (!obj(a) || !str(a.id) || ACT_STATES.indexOf(a.state) < 0) continue;
        const k = obj(a.keys) || {};
        const A = { key: G.id + "/" + str(a.id), g: G, id: str(a.id), label: str(a.label) || str(a.id), desc: str(a.desc), act: str(a.act),
                    press: a.press === true, analog: a.analog === true,
                    keys: { kb: list(k.kb).map(str).filter(Boolean), mouse: list(k.mouse).map(str).filter(Boolean),
                            pad: list(k.pad).map(str).filter(Boolean), js: list(k.js).map(str).filter(Boolean) },
                    state: a.state, input: "", mode: "", row: null, with: [], slot: a.slot_cleared === true,
                    isNew: a.new === true, hidden: a.hidden === true, dup: false, hay: "", inputs: kxInputs(a.inputs) };
        const ref = a.state === "bound" ? a : a.state === "stock" ? obj(a.stock) : a.state === "cleared" ? obj(a.cleared) : null;
        if (ref) {
          A.input = str(ref.input);
          A.row = rowById.get(str(ref.row)) || null;
        }
        if (a.state === "bound") A.mode = str(a.mode);
        if (a.state === "stock") A.with = list(ref && ref.with).map(str).filter(Boolean);
        G.actions.push(A);
      }
      const seen = new Map();
      for (const A of G.actions) seen.set(A.label, (seen.get(A.label) || 0) + 1);
      for (const A of G.actions) A.dup = seen.get(A.label) > 1;
      G.n = actCount(G.actions);
      groups.push(G);
    }
    const byName = new Map();
    for (const G of groups) byName.set(G.name, (byName.get(G.name) || 0) + 1);
    for (const G of groups) if (byName.get(G.name) > 1 && !G.unnamed) G.sub = G.id;
    const all = [];
    for (const G of groups) {
      for (const A of G.actions) {
        const r = A.state === "bound" && A.row;
        A.hay = [A.label, A.id, A.desc, G.name, G.sub].concat(r ? [r.label, r.where, r.group] : []).join(" ").toLowerCase();
        all.push(A);
      }
    }
    const parts = { 1: [], 2: [], 3: [] };
    for (const G of groups) if (G.actions.length) parts[G.part].push(G);
    const b = obj(meta.build) || {}, src = obj(meta.sources) || {}, acts = obj(meta.activation) || {};
    const activation = new Map(), tags = new Map();
    for (const name of Object.keys(acts)) {
      activation.set(name, str(obj(acts[name]) && acts[name].words));
      tags.set(name, str(obj(acts[name]) && acts[name].tag));
    }
    // stage P3: the saved profile's word (none in a list made before stage K1a: the keys are "?")
    const sv = obj(meta.saved);
    // stage C2: what the list says of itself: kept, gone since, problems
    const nameOf = new Map(groups.map((G) => [G.id, G.name + (G.sub ? " · " + G.sub : "")]));
    const removed = list(meta.removed).filter(obj).map((x) => ({ label: str(x.label) || str(x.id), group: nameOf.get(str(x.group)) || str(x.group) }))
      .filter((x) => x.label);
    const problems = list(meta.problems).filter(obj).map((x) => ({ kind: str(x.kind), map: str(x.map), action: str(x.action),
                                                                   inputs: list(x.inputs).map(str), where: list(x.defined_in).map(str).filter(Boolean),
                                                                   // stage P3: the other kinds' fields (tools/gamedata.py, RIG.md)
                                                                   of: str(x.of), count: num(x.count) && x.count > 0 ? Math.floor(x.count) : 0,
                                                                   token: str(x.token), dev: str(x.dev), why: str(x.why), at: str(x.where),
                                                                   tool: str(x.tool) }));
    return { groups: groups, parts: parts, all: all, total: actCount(all), lists: kxLists(json.lists),
             meta: { build: str(b.version), generated: str(meta.generated), source: str(src.game), activation: activation,
                     kept: meta.game_read === false, previous: str(obj(meta.previous) && meta.previous.version), removed: removed,
                     problems: problems, tags: tags, saved: sv ? { read: sv.read === true, why: str(sv.why) } : null } };
  }
  /* Stage P3 (plan T781 §4.2, §4.4): an action's or a list item's `inputs` as the page keeps them, read as
     the rest of the list is: strings only, at most KEYS_MAX.inputs, each binding's words and its `was`
     bounded as a press draws them (KEYS_MAX.words, KEYS_MAX.was); anything else left out, never thrown on.
       input {dev, raw, parts, mode, user (src "user"), cleared, was [[word]], axis} */
  function kxInputs(xs) {
    if (!Array.isArray(xs)) return [];
    const words = (p) => (Array.isArray(p) ? p.filter((w) => typeof w === "string" && w).slice(0, KEYS_MAX.words) : []);
    const out = [];
    for (const x of xs.slice(0, KEYS_MAX.inputs)) {
      if (!x || typeof x !== "object" || KEY_DEVS.indexOf(x.dev) < 0) continue;
      const was = (Array.isArray(x.was) ? x.was : []).slice(0, KEYS_MAX.was)
        .map((w) => (w && typeof w === "object" ? words(w.parts) : [])).filter((w) => w.length);
      // the input's `src` (RIG.md: "user" for the player's own binding) is only read, and read into a
      // name of its own: the page's one image source is a rig diagram's, and the content-policy test
      // reads any `.src` followed by "=" as an image source set (test_page_static, ContentPolicy)
      const from = x.src;
      const I = { dev: x.dev, raw: typeof x.raw === "string" ? x.raw : "", parts: words(x.parts), mode: typeof x.mode === "string" ? x.mode : "",
                  user: from === "user", cleared: x.cleared === true, was: was, axis: x.axis === true };
      if (I.cleared ? I.user : I.parts.length) out.push(I);
    }
    return out;
  }
  /* `lists` (stage K1b, RIG.md) as the four "Off the rig" pages read it, or null (absent, null, or not an
     object): {activities: Map name -> list, contexts: Map name -> list, tools: [{family, name,
     heads: [{family, name}]}]}, a list {title, total, items: [{key, label, act, inputs}]}, at most
     KX_ITEMS items each; an item without a label is left out. */
  function kxLists(L) {
    const obj = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : null);
    const str = (x) => (typeof x === "string" ? x : "");
    if (!obj(L)) return null;
    const one = (x) => {
      if (!obj(x)) return null;
      const items = [];
      for (const it of (Array.isArray(x.items) ? x.items : []).slice(0, KX_ITEMS)) {
        if (!obj(it) || !str(it.label)) continue;
        items.push({ key: str(it.map) + "/" + str(it.id), label: it.label, act: str(it.act), inputs: kxInputs(it.inputs) });
      }
      return { title: str(x.title), total: num(x.total) && x.total >= 0 ? Math.floor(x.total) : items.length, items: items };
    };
    const named = (g) => {
      const out = new Map();
      if (obj(g)) for (const k of Object.keys(g)) { const l = one(g[k]); if (l) out.set(k, l); }
      return out;
    };
    const tool = (t) => (obj(t) && str(t.name) ? { family: str(t.family), name: t.name,
      heads: (Array.isArray(t.heads) ? t.heads : []).slice(0, KX_ITEMS).map(tool).filter(Boolean) } : null);
    return { activities: named(L.activities), contexts: named(L.contexts),
             tools: (Array.isArray(L.tools) ? L.tools : []).slice(0, KX_ITEMS).map(tool).filter(Boolean) };
  }
  /* One rule from a kept input to a press (KY-V25): the tag is the activation mode's (`_meta.activation`),
     of the input's own mode, else the action's; `changed` is the user's binding; `was` the replaced
     bindings' words; `cleared` as sent; `shared` given by the pane (two of its actions hold the same
     `dev` and `raw`). */
  function kxPress(I, act, tags, shared) {
    if (I.cleared) return { dev: I.dev, cleared: true, was: I.was };
    return { dev: I.dev, parts: I.parts, tag: tags.get(I.mode || act) || "", changed: I.user, was: I.was, shared: shared === true };
  }
  function actCount(actions) {
    const n = { listed: actions.length, bound: 0, unbound: 0, stock: 0, cleared: 0, new: 0 };
    for (const A of actions) {
      n[A.state] += 1;
      if (A.isNew) n.new += 1;
    }
    return n;
  }
  /* Search on Actions: every word must occur in the action's label, internal name, description or
     group, or, when it is bound, its control's label, place and group. A number finds the actions
     bound to that button (or a number in the label: "Slot 1"). */
  function actMatches(A, tokens) {
    return tokens.every((x) => {
      if (/^\d+$/.test(x)) {
        const r = A.state === "bound" && A.row;
        return !!r && r.nums.indexOf(parseInt(x, 10)) >= 0 || new RegExp("(^|\\D)" + x + "(\\D|$)").test(A.label);
      }
      return A.hay.indexOf(x) >= 0;
    });
  }
  const actTokens = (q) => q.toLowerCase().split(/\s+/).filter(Boolean);
  /* A group's live modes, under the page's filter: is it dead there? (Mining or Salvage: dead in
     that mode; Flight: dead in all three of its modes.) Unknown or unrecorded is never dead. */
  function actDead(G, f, M) {
    if (G.scope !== "ship" || !G.modes || f === "all") return false;
    const L = M.live[f] || [];
    return L.length > 0 && L.every((id) => G.modes.dead.indexOf(id) >= 0);
  }
  function actNames(ids, M) {              // ["combat", "mining"] -> "Combat and Mining"
    const xs = ids.map((id) => M.modeName[id] || id);
    return xs.length > 1 ? xs.slice(0, -1).join(", ") + " and " + xs[xs.length - 1] : xs.join("");
  }
  function actModesLine(G, M) {
    if (!G.modes) return "Operator modes not recorded";
    if (!G.modes.live.length) return "Operator modes not known";
    const every = G.modes.live.length === M.modes.length;
    return (every ? "Live in every operator mode" : "Live in " + G.modes.live.map((id) => M.modeName[id] || id).join(", ")) +
      (G.modes.unknown.length ? " · not known: " + G.modes.unknown.map((id) => M.modeName[id] || id).join(", ") : "");
  }
  /* A collapsed row's hint (stage P3, KY-V26): the keyboard key in force, else the mouse one, in the
     builder's words ("Keyboard Left Alt + N"; a mouse press names the mouse itself, "Right mouse button",
     else "Mouse" goes first). Nothing for a cleared slot, and nothing at all for a list made before the
     keys were read (no `_meta.saved`). The words are the builder's alone (the page's own key words went). */
  function actKeyHint(A, saved) {
    if (!saved) return "";
    for (const d of ["kb", "mouse"]) {
      const I = A.inputs.find((x) => x.dev === d && !x.cleared);
      if (!I) continue;
      const w = I.parts.join(" + ");
      return d === "kb" ? "Keyboard " + w : /mouse/i.test(w) ? w : "Mouse " + w;
    }
    return "";
  }
  const actInput = (s) => s.replace("_", " ");      // "js2_button57" -> "js2 button57"
  function actNumber(n) {
    return n >= 0 && n < ACT_NUMBERS.length ? ACT_NUMBERS[n] : String(n);
  }
  /* The status of a bound action's own job on its control (rig.json): the job that names it; else
     the variant whose mode is the action's part of the row; else the row's own status. */
  function actJob(A) {
    const r = A.state === "bound" && A.row;
    if (!r) return null;
    const j = r.jobs.find((x) => x.actions.indexOf(A.id) >= 0);
    if (j) return { press: j.press, status: j.status, when: j.when };
    const e = r.acts.find((x) => x.action === A.id && x.map === A.g.id);
    const v = e && e.part !== "primary" ? r.variants.find((x) => x.mode === e.part) : null;
    if (v) return { press: "", status: v.status, when: v.when };
    return { press: "", status: r.status, when: r.when };
  }
  /* A problem of the list (`_meta.problems`, RIG.md) as the red notice says it:
     the parts of one sentence, the action's name in the terminal's type face. The design words
     `unknown` and `no-row`; the other kinds say what tools/gamedata.py found, and what root
     AGENTS.md §2.5 and §10 record the game doing with it. */
  const ACT_DEV_TYPES = { js: "joystick", gp: "gamepad", kb: "keyboard", mo: "mouse" };   // tools/gamedata.py device_of()
  const ACT_KEY_DEVS = { kb: "keyboard", mouse: "mouse", pad: "controller" };              // an input's `dev` (RIG.md)
  const ACT_MORE = {                   // what a `more` problem counts, by its `of`
    "saved-unread": "rebinds of the game's saved profile with a device prefix this page does not know, or an input over 100 characters",
    "saved-unknown": "rebinds of the game's saved profile for an action this build of the game does not have",
    "unworded-key": "keys with no words in the list's tables",
  };
  function actProblem(P) {
    const name = h("span", "ar__code", (P.map || "?") + " / " + (P.action || "?"));
    const code = (x) => h("span", "ar__code", x || "?");
    // as tools/gamedata.py reads an input: a joystick one starts "js<n>_" (lower case); one with
    // nothing after a device's prefix is a clear, which empties that device's slot of the action
    const raw = P.inputs.map((x) => x.trim());
    const isJs = (x) => /^js\d+_/.test(x), isClear = (x) => /^(js|gp|kb|mo)\d+_$/.test(x);
    const typeOf = (x) => { const m = /^(js|gp|kb|mo)\d+_/.exec(x); return m ? m[1] : ""; };
    const typeWord = (t) => ACT_DEV_TYPES[t] || "unprefixed";
    const word = (x) => (!x ? "an empty input" : isClear(x) ? "a clear of " + x.slice(0, -1) : actInput(x));
    const ins = raw.map(word);
    const one = ins.join(", ") || "an input";
    const last = raw.filter(isJs).pop();       // the joystick input the game keeps: the last joystick rebind
    const kept = last === undefined ? "" : isClear(last) ? "a clear, which empties the slot (and removes a game default it had)"
      : actInput(last);
    const binds = "MOZA.xml binds " + one + " to ";
    const say = (before, after) => [before, name, after];      // one sentence around the action's name
    switch (P.kind) {
      case "unknown":
        return say(binds, ", which this build of the game does not have. That binding is dead.");
      case "no-row":
        return say(binds, ", which the rig reference has no control for: its data is older than the profile.");
      case "wrong-map":
        return say(binds, ", but this build of the game has that action in " + (P.where.join(", ") || "another group") +
                   ". The game drops a binding filed in another group: that binding is dead.");
      case "multi-bind": {
        // one slot per device type (root AGENTS.md §2.5): the types given two or more inputs, each named
        const types = [];
        for (const x of raw) if (types.indexOf(typeOf(x)) < 0 && raw.filter((y) => typeOf(y) === typeOf(x)).length > 1) types.push(typeOf(x));
        if (!types.length) return say("MOZA.xml gives ", " more than one input (" + one + ").");
        const keeps = types.map((t) => {
          const l = raw.filter((y) => typeOf(y) === t).pop();
          return "of the " + typeWord(t) + " ones, the last, " +
            (isClear(l) ? "a clear, which empties the slot" + (t === "js" ? " (and removes a game default it had)" : "") : actInput(l));
        });
        return say("MOZA.xml gives ", " more than one " + types.map((t) => typeWord(t) + " input").join(" and more than one ") +
                   " (" + one + "). The game keeps one input of each device type for an action: " + keeps.join("; ") + ".");
      }
      case "other-device": {
        // only the inputs that are not joystick ones are this problem's; the slot is the game's only
        // when no joystick rebind is among them (review T133, F1)
        const other = raw.filter((x) => !isJs(x)).map(word).join(", ") || "an input";
        return kept ? say("MOZA.xml binds ", " to " + other + " as well, which is not a joystick input; the action's joystick slot holds " +
                          (isClear(last) ? "a clear (the slot is emptied)" : kept) + ".")
                    : say("MOZA.xml binds ", " to " + other + ", which is not a joystick input: the action's joystick slot stays as the game has it.");
      }
      case "extra-default":
        return say("The game gives ", " more than one joystick default, or one with a modifier (" + P.inputs.join(", ") +
                   "): the list takes the first plain one as its default on joystick 1.");
      case "unchecked":
        return say(binds, ", which the list kept from the last build does not hold: the game's files could not be read, so it is not checked.");
      // stage K1a's: the game's saved profile (the keys the user changed in the game's menu)
      case "saved-unread":
        return say("The game's saved profile rebinds ", " to " + one + ", with a device prefix this page does not know or an input over " +
                   "100 characters. That rebind is not applied here, so the keys shown for this action may not be the game's.");
      case "saved-unknown":
        return say("The game's saved profile rebinds ", " (" + one + "), which this build of the game does not have in that group. " +
                   "That rebind is not shown.");
      // A sentence whose first part is joined from strings names that part first: an array that opens on
      // `"..." +` is, to the content-policy test, a property key joined from strings.
      case "unworded-key": {
        const lead = "The " + (ACT_KEY_DEVS[P.dev] ? ACT_KEY_DEVS[P.dev] + " " : "") + "key the game names ";
        return [lead, code(P.token), " has no words in the list's tables, so it is shown as the game writes it."];
      }
      case "more": {
        const line = "And " + P.count + " more " + (ACT_MORE[P.of] || "problems of the kind " + (P.of || "none given")) + ", not listed.";
        return [line];
      }
      // stage K1b's: the hand table, dashboard/reference/keys.hand.json
      case "list-unknown":
        return P.tool ? ["The hand table names the hand tool ", code(P.tool), ", whose name this build of the game does not have. " +
                         "It is left out of the Hand tools page."]
          : ["The hand table names ", code(P.action ? P.map + " / " + P.action : P.map), " in " + (P.at || "its lists") +
             ", which this build of the game does not have. That entry is left out."];
      case "list-unworded":
        return say("In the hand table's " + (P.at || "list") + ", ", " has a key but neither a menu name nor words of its own. " +
                   "It is left out of that list.");
      case "lists-unread": {
        const line = "The hand table could not be read (" + (P.why || "no reason given") + "), so the list has none of the Keyboard only, " +
                     "Ground vehicle, Hand tools and On foot pages' lists.";
        return [line];
      }
      default:
        return say("MOZA.xml: a problem with ", " (" + one + ") of a kind this page does not know: " + (P.kind || "none given") + ".");
    }
  }

  /* Text selected in a row by a drag (its internal name, to copy it): the click that ends the drag
     is not taken (it closed the row: review T064). A plain click collapses the selection first. */
  function actSelecting(li) {
    const s = window.getSelection();
    return !!s && !s.isCollapsed && (li.contains(s.anchorNode) || li.contains(s.focusNode));
  }

  function rigMount(root, M, mode) {
    // Find's list (controls or actions); on Actions: the rail entry (ship, off, or "g:" + a group),
    // the state key, part 3 unfolded, the open action, and the entry clicked while text is typed
    // arr: how the page shown is laid out ("beside", "stacked", "scroll"; null on Find); gave: its
    // diagram under the floor, at p.least, to keep its rows in sight (both fit()'s, in drawPage); kx: the
    // "Off the rig" page the head's tab opens (the one shown last there)
    const st = { page: M.pages.length ? M.pages[0].id : "find", mode: mode, q: "", sel: null,
                 list: "controls", grp: "ship", key: "all", fold: false, asel: null, qgrp: null, arr: null, gave: false,
                 kx: KX_PAGES[0][0] };
    // fit()'s choice for a page and view-region size, kept while the reference is mounted: a filter,
    // opening a row, pointing and the service's messages never change a page's layout
    const layouts = new Map();
    // the actions list, once fetched: wanted (asked for by Find once: nothing is fetched before),
    // rev (the service's `rev` the last fetch was made under); heard: the service's last word (rigHear)
    const acts = { model: null, loading: null, error: null, wanted: false, rev: null };
    let heard = rig.heard;
    let hot = null, fitWatch = null, moreWatch = null, pageFit = null;   // pageFit: the page drawn's fit()
    root.textContent = "";
    const head = h("header", "rig__head");
    const body = h("div", "rig__main");
    root.append(head, body);
    const rowById = new Map(M.rows.map((r) => [r.id, r]));
    const filterName = (f) => (RIG_FILTERS.find((x) => x[0] === f) || [f, f])[1];

    function change(patch, keepFind) {
      Object.assign(st, patch);
      draw(keepFind);
    }

    // ---- the head: the pages (by device), the marks' key, the mode filter
    function drawHead() {
      head.textContent = "";
      const tabs = h("nav", "tabs");
      tabs.setAttribute("aria-label", "Rig part");
      const group = (label) => {
        const row = h("div", "tabs__row");
        row.setAttribute("role", "tablist");
        tabs.appendChild(h("div", "tabs__g", label ? h("span", "cap tabs__k", label) : null, row));
        return row;
      };
      const tab = (id, name, numbers, count, ico) => {
        const b = rigButton("tab" + (count ? " tab--em" : ""));
        b.setAttribute("role", "tab");
        b.setAttribute("aria-selected", String(st.page === id));
        b.dataset.page = id;
        b.append(h("span", "tab__name", ico ? icon(ico) : null, name),
                 h("span", "tab__n num", count ? count + " " + st.mode : numbers));
        if (count) b.title = count + " of these controls change in " + st.mode + " mode";
        b.addEventListener("click", () => { if (st.page !== id) change({ page: id, sel: null }); });
        return b;
      };
      // the "Off the rig" button (stage P3; DECISIONS RG-9, the user's choice of Dec 14): on the head's
      // second row, at its left before the marks' key, one line tall in the filter buttons' look, so the
      // row of tabs and every diagram page keep their room; pressed on any of its four pages, it opens the
      // one shown last (st.kx)
      const kxOpen = () => {
        const b = rigButton("kx-open", "Off the rig");
        b.dataset.page = "kx";
        b.setAttribute("aria-pressed", String(KX_PAGE_IDS.has(st.page)));
        b.title = KX_PAGES.map((p) => p[1]).join(", ");
        b.addEventListener("click", () => { if (!KX_PAGE_IDS.has(st.page)) change({ page: st.kx, sel: null }); });
        return b;
      };
      const counted = st.mode === "mining" || st.mode === "salvage";
      let lead = 0, row = null, dev = null;
      for (const p of M.pages) {
        if (p.device !== dev) {
          dev = p.device;
          row = group(p.devName);
        }
        const n = counted ? p.rows.concat(p.axes).filter((r) => rigLeads(r, st.mode, M)).length : 0;
        lead += n;
        row.appendChild(tab(p.id, p.tab, p.numbers, n, null));
      }
      group("").appendChild(tab("find", "Find", "all " + M.total, lead, "find"));
      head.appendChild(tabs);

      // The key and the filter travel together (`rig__tools`): beside the tabs when the row has
      // room for all three, on a row of their own when it does not (style.css), never on top. The
      // "Off the rig" button rides at the key's left (`rig__left`).
      const legend = h("div", "legend");
      legend.setAttribute("aria-label", "Marks");
      for (const k of Object.keys(RIG_MARKS)) legend.appendChild(rigMark(k, null, true, false));
      const tools = h("div", "rig__tools", h("div", "rig__left", kxOpen(), legend));
      head.appendChild(tools);

      const detents = (M.live[st.mode] || []).map((id) => (M.modes.find((x) => x.id === id) || {}).detent).filter(num);
      const modes = h("div", "modes", h("span", "cap modes__k", detents.length ? "Mode · knob " + rigRanges(detents) : "Mode"));
      const mrow = h("div", "modes__row");
      for (const [id, label] of RIG_FILTERS) {
        const b = rigButton("mode", label);
        b.dataset.mode = id;
        b.setAttribute("aria-pressed", String(st.mode === id));
        b.addEventListener("click", () => { if (st.mode !== id) change({ mode: id }, true); });
        mrow.appendChild(b);
      }
      modes.appendChild(mrow);
      tools.appendChild(modes);
    }

    // ---- a page: the diagram and its rows
    function drawPage(p) {
      const wrap = h("div", "rig__body" + (p.image ? "" : " rig__body--bare"));
      wrap.dataset.page = p.id;
      const all = p.rows.concat(p.axes);
      const pane = h("div", "rows");
      const scroll = h("div", "rows__scroll");
      const lists = (f, sel) => [rigList(p.rows, f, M, sel, false, true)].concat(   // the rows as drawn under a filter
        p.axes.length ? [h("h3", "cap rows__k", "Axes"), rigList(p.axes, f, M, sel, false, true)] : []);
      scroll.append(...lists(st.mode, st.sel));
      pane.appendChild(scroll);
      const notes = RIG_NOTES && p.notes.length ? pane.appendChild(rigNotes(p, "rnote rnote--rows")) : null;
      pane.appendChild(more(scroll, pane, notes));
      if (p.image) {
        const fig = h("figure", "dg frame", h("figcaption", "dg__cap", h("span", "cap", p.devName + " · " + p.title)));
        const stage = h("div", "dg__stage");
        const art = h("div", "dg__art");
        // The diagram's PNG as a mask over a box in the text color (style.css, .dg__img), so its
        // line work follows the base color. p.image was checked against RIG_IMAGE in rigModel.
        const img = h("div", "dg__img");
        img.setAttribute("role", "img");
        img.setAttribute("aria-label", (p.caption || p.title) + ": the manufacturer's diagram");
        img.style.setProperty("--art", 'url("/rig/' + p.image + '")');   // requested when the box is drawn, not before
        art.appendChild(img);
        const discs = [];
        for (const r of all) {
          if (r.unbound && !RIG_SHOW_UNBOUND) continue;
          const o = rigJob(r, st.mode, M);
          const kind = o.kind === "change" || o.kind === "own" ? " dn--em" : o.kind === "none" ? " dn--quiet" : o.kind === "unbound" ? " dn--off" : "";
          for (const d of r.discs) {
            const b = rigButton("dn" + (d.n === null ? " dn--axis" : d.box ? " dn--box" : "") + kind + (st.sel === r.id ? " is-sel" : ""),
                                d.n === null ? "" : String(d.n));
            b.dataset.key = r.id;
            b.title = (d.n === null ? d.word || r.label : d.n) + ": " + o.text;
            if (d.n === null) b.setAttribute("aria-label", rigDashes(r.label));
            art.appendChild(b);
            discs.push({ d: d, b: b });
          }
        }
        stage.appendChild(art);
        fig.appendChild(stage);
        const dnotes = RIG_NOTES && p.notes.length ? fig.appendChild(rigNotes(p, "rnote rnote--dg")) : null;
        wrap.appendChild(fig);

        /* The layout and the diagram's scale: the diagram at the
           largest scale its place allows (up to --dg-max), the numbers over it, never under the
           page's floor (p.floor). One layout serves the page under every filter, decided with the
           rows as each of RIG_FITTED draws them (none opened). The stylesheet names the view region's
           arrangement (--rig-arr):
             duo     terminal on: the diagram beside its rows, whose column first takes width from it
                     while rows would scroll under a filter (RIG_ROWS_GROW), then gives width back,
                     down to RIG_ROWS_MIN, while the diagram is under its floor; where that would put
                     rows out of sight it stops, and the floor gives way to p.least (RIG_DISC_GAP_LEAST
                     between round numbers: `gave`); where no width brings every row into sight, it
                     stays beside at p.least or above with the most rows in sight (most(), `gave`).
                     Or the diagram above its rows (rig__body--stack,
                     the rows in two columns from 900 px), drawn at the scale that keeps every row in
                     sight under each filter, and kept when under one of them stacking draws the
                     diagram RIG_STACK_GAIN times larger than beside
             wide    landscape, terminal off: beside, 40 / 60; under its floor, the rows column
                     searched as in duo (besideFit)
             tall    portrait, terminal off: above the rows, held as stacked is; under its floor at
                     p.least or above with every row in sight (`gave`), else at p.least, its rows
                     scrolling under it
             narrow  under 860 px: scrolled, below
           Where no arrangement holds the floor (beside or above, not even at p.least), the section
           scrolls as a whole (rig--scroll; draw() brings an opened row into sight in it, each page
           from its top): the diagram at the largest scale that leaves every row in sight under it, up
           to --dg-max by width, else at its floor (the most rows in sight). A note under
           the diagram never costs it its size. The choice is kept per page and room (`layouts`: the
           view region's size and the head's height), so a filter, a row opened, a pointer or a
           message never moves it; fit() runs when a page is drawn and when the view region changes
           size, never on the tick. */
        const max = () => parseFloat(getComputedStyle(fig).getPropertyValue("--dg-max")) || 2;
        const room = discs.length ? 16 : 0;            // a number at the art's edge overhangs it a little
        const widthScale = () => Math.min((stage.clientWidth - room) / p.w, max());
        const scaleNow = () => Math.max(0.25, Math.min(widthScale(), (stage.clientHeight - room) / p.h));
        const rowsIn = () => scroll.scrollHeight <= scroll.clientHeight + 1;
        const holds = (s, floor) => s >= floor - 0.0005;
        const rowsW = () => parseFloat(wrap.style.getPropertyValue("--rows-w")) || null;
        const apply = (L) => {
          root.classList.toggle("rig--scroll", L.arr === "scroll");
          wrap.classList.toggle("rig__body--stack", !!L.stack);
          for (const k of ["--rows-w", "--dg-h", "--rows-h"]) wrap.style.removeProperty(k);
          if (L.rowsW) wrap.style.setProperty("--rows-w", L.rowsW + "px");
          if (L.dgH) wrap.style.setProperty("--dg-h", L.dgH + "px");             // the diagram's row, held at its art
          if (L.dgH && L.arr === "stacked") wrap.style.setProperty("--rows-h", "minmax(0, 1fr)");   // the rows: the rest
        };
        // the figure's height with its art at scale s: all that is not the stage, then the art and its overhang
        const tight = (s) => fig.offsetHeight - stage.clientHeight + Math.ceil(p.h * s + room);
        const measure = () => {
          const shown = Array.from(scroll.childNodes), top = scroll.scrollTop;
          const each = new Map(RIG_FITTED.map((f) => [f, lists(f, null)]));
          const under = (f) => scroll.replaceChildren(...each.get(f));
          const every = (fn) => RIG_FITTED.map((f) => { under(f); return fn(); });
          const allIn = () => every(rowsIn).every(Boolean);
          const setW = (w) => (w ? wrap.style.setProperty("--rows-w", w + "px") : wrap.style.removeProperty("--rows-w"));
          let base = 0;                                  // the rows column's own width (the stylesheet's)
          // rows that would scroll under a filter take width from the diagram, up to RIG_ROWS_GROW
          // past the column's own width and never past `floor`; true when every row is then in sight
          const grow = (floor) => {
            if (!RIG_ROWS_GROW || getComputedStyle(wrap).gridTemplateColumns.split(" ").length !== 2) return false;
            for (let w = pane.offsetWidth + 20; w <= base + RIG_ROWS_GROW && !allIn(); w += 20) {
              const was = rowsW();
              setW(w);
              if (pane.offsetWidth !== w || widthScale() < floor) {   // not a column that takes it, or the diagram too small
                setW(was);
                break;
              }
            }
            return allIn();
          };
          // with every row in sight and the width holding the diagram under its floor, the rows give
          // width back, unless that puts a row out of sight: then it stops, and says so (true); never
          // while a row is out of sight (review T148)
          const narrow = () => {
            for (let w = pane.offsetWidth; w > RIG_ROWS_MIN && !holds(scaleNow(), p.floor) && widthScale() < (stage.clientHeight - room) / p.h;) {
              if (!allIn()) return false;
              const was = rowsW();
              w = Math.max(RIG_ROWS_MIN, w - 20);
              setW(w);
              if (pane.offsetWidth !== w) {             // not a column that takes it
                setW(was);
                break;
              }
              if (!allIn()) {
                setW(was);
                return true;
              }
            }
            return false;
          };
          // rows fully in sight from the list's top, under the filter drawn
          const seen = () => {
            const z = drawnScale(), b = scroll.getBoundingClientRect().bottom / z + 1;
            return Array.from(scroll.querySelectorAll(".rr")).filter((r) => r.getBoundingClientRect().bottom / z <= b).length;
          };
          // the diagram under its floor beside its rows, with rows out of sight at every width that
          // holds the floor or even p.least: the rows column takes the width, between RIG_ROWS_MIN and
          // RIG_ROWS_GROW past its own, that leaves the most rows in sight under the worst filter
          // (then under all three, then the larger diagram), the diagram at p.least or above; false
          // when no width holds p.least (review T148's second round: the section scrolled, every
          // row below the diagram)
          const most = () => {
            if (getComputedStyle(wrap).gridTemplateColumns.split(" ").length !== 2) return false;
            const was = rowsW();
            const better = (a, b) => { const i = a.findIndex((v, k) => v !== b[k]); return i >= 0 && a[i] > b[i]; };
            let pick = null;
            for (let w = base + RIG_ROWS_GROW; ; w = Math.max(RIG_ROWS_MIN, w - 20)) {
              setW(w);
              const s = scaleNow();
              if (pane.offsetWidth === w && holds(s, p.least)) {   // a column that takes it, the diagram at p.least or above
                const n = every(seen), score = [Math.min(...n), n.reduce((a, b) => a + b, 0), s];
                if (!pick || better(score, pick.score)) pick = { w: w, score: score };
              }
              if (w <= RIG_ROWS_MIN) break;
            }
            setW(pick ? pick.w : was);
            return !!pick;
          };
          try {
            scroll.scrollTop = 0;                        // rows counted from the list's top (seen)
            apply({ arr: "beside" });
            if (dnotes) dnotes.hidden = true;          // measured without the notes, which come back where they cost nothing
            if (notes) notes.hidden = true;
            const css = getComputedStyle(root).getPropertyValue("--rig-arr").trim() || "duo";
            // the section scrolled, the rows under the diagram: the diagram at the largest scale that
            // leaves the most rows in the section's sight under it (as many as at its floor, under each
            // fitted filter, the section at its top: every row where they fit), never under its floor,
            // never larger than the section shows whole (with no row in sight even at the floor, that
            // size, as before) (T151, review T148's last round: drawn as tall as the section, Right
            // module showed 3 of its 13 rows with a 100 px alert, none at 1080x1600)
            const scrolled = () => {
              const at = (s) => ({ arr: "scroll", s: s, dgH: tight(s) });
              // px left between the lowest row in the section's sight and its bottom, the section at its
              // top (Infinity: no row in sight)
              const below = () => {
                const z = drawnScale(), edge = root.getBoundingClientRect().top / z - root.scrollTop + root.clientHeight;
                let low = -Infinity;
                for (const n of scroll.querySelectorAll(".rr")) {
                  const b = n.getBoundingClientRect().bottom / z;
                  if (b <= edge + 1) low = Math.max(low, b);
                }
                return low === -Infinity ? Infinity : edge - low;
              };
              apply({ arr: "scroll" });
              const chrome = fig.offsetHeight - stage.clientHeight;   // as large as the section shows whole, at most
              const whole = Math.max(p.floor, Math.min(widthScale(), (root.clientHeight - chrome - room) / p.h));
              apply(at(p.floor));                        // the rows the floor leaves in sight, under each filter, stay in sight
              const slack = Math.min(...every(below));
              return at(slack === Infinity ? whole : Math.min(whole, p.floor + Math.max(0, slack - 1) / p.h));
            };
            // beside its rows (duo, and wide under its floor): the rows column takes width while rows
            // would scroll, gives it back while the diagram is under its floor, then, still under it,
            // keeps p.least or above (`gave`) with every row in sight or the most (most()). `all`:
            // every row in sight under each filter (rigChoose)
            const besideFit = () => {
              base = pane.offsetWidth;
              let gave = false;
              if (!grow(p.floor)) {                      // rows still out of sight at the floor: past it, down to p.least,
                const held = rowsW();                    // only when that brings every row into sight
                if (grow(p.least)) gave = !holds(scaleNow(), p.floor);
                else setW(held);
              } else {
                gave = narrow() && !holds(scaleNow(), p.floor);
              }
              // still under the floor: beside keeps it at p.least or above, marked `gave`, with every row
              // in sight where it has them, else at the width that leaves the most in sight (most());
              // the section scrolls only when beside cannot hold even p.least (rigChoose)
              if (!holds(scaleNow(), p.floor)) {
                if (!holds(scaleNow(), p.least) || !allIn()) most();
                gave = !holds(scaleNow(), p.floor) && holds(scaleNow(), p.least);
              }
              return { arr: "beside", rowsW: rowsW(), gave: gave, s: scaleNow(), all: allIn() };
            };
            if (css === "narrow") return scrolled();
            if (css === "wide") {                        // 40 / 60; under its floor the rows give the diagram width first (T151)
              if (holds(scaleNow(), p.floor)) return { arr: "beside" };
              const b = besideFit();
              return holds(b.s, b.gave ? p.least : p.floor) ? b : scrolled();
            }
            if (css === "tall") {                        // above the rows already: held at the smallest scale of the filters
              const s = Math.min(...every(scaleNow));
              if (holds(s, p.floor)) return { arr: "stacked", dgH: tight(s) };
              if (holds(s, p.least)) return { arr: "stacked", dgH: tight(s), gave: true };   // every row in sight (T151)
              // rows out of sight even at p.least: the diagram there, the rows scrolling under it, when
              // that leaves a row in sight under each filter (T151)
              if (holds(widthScale(), p.least)) {
                const L = { arr: "stacked", dgH: tight(p.least), gave: !holds(p.least, p.floor) };
                apply(L);
                L.dgH = tight(p.least);                  // read again with the row at that size: squeezed under the rows,
                apply(L);                                // the stage gave too little of the figure's height to its frame
                if (every(seen).every((n) => n > 0)) return L;
              }
              return scrolled();
            }
            const beside = besideFit();
            apply({ arr: "stacked", stack: true });
            const ss = every(scaleNow), s = Math.min(...ss);   // the rows at their own height: every row in sight
            const pick = rigChoose(p.floor, p.least, beside, ss);
            if (pick === "stacked") return { arr: "stacked", stack: true, dgH: tight(s) };
            if (pick === "beside") return beside;
            return scrolled();
          } finally {
            scroll.replaceChildren(...shown);
            scroll.scrollTop = top;                      // where the rows were scrolled to (review T148)
          }
        };
        const fit = () => {
          if (!wrap.isConnected) return;
          // the page's room: the view region less the head, whose height can follow the filter's tab
          // words in the roomy landscape shape (where the arrangement is the stylesheet's alone)
          const key = p.id + "|" + ui.view.clientWidth + "x" + ui.view.clientHeight + "|" + head.offsetHeight;
          // where the rows were scrolled to, and the section (rig--scroll), kept through a new layout (review T148)
          const top = scroll.scrollTop, rtop = root.scrollTop;
          let L = layouts.get(key);
          if (!L) {
            if (layouts.size > 400) layouts.clear();
            L = measure();
            layouts.set(key, L);
          }
          apply(L);
          scroll.scrollTop = top;
          root.scrollTop = rtop;
          st.arr = L.arr;
          st.gave = !!L.gave;
          const byWidth = widthScale();
          if (dnotes) {
            dnotes.hidden = false;
            if (L.arr === "scroll" || scaleNow() < byWidth - 0.004) dnotes.hidden = true;
          }
          if (notes) {
            notes.hidden = false;
            notes.hidden = !rowsIn();
          }
          const s = L.arr === "scroll" ? L.s : scaleNow();
          const px = (v) => (Math.round(v * s * 100) / 100) + "px";
          art.style.width = px(p.w);
          art.style.height = px(p.h);
          for (const x of discs) {
            const d = x.d, k = x.b.style;
            k.left = px(d.x);
            k.top = px(d.y);
            if (d.n === null) {                        // an axis word: a box around the art's own word
              k.width = (Math.round(d.w * s) + 14) + "px";
              k.height = (Math.round(d.h * s) + 12) + "px";
            } else {                                   // the page's mark covers the art's own, in its shape
              const side = (v, min) => Math.max(min, Math.round(v * s) + 2);
              const w = d.box ? side(d.w, RIG_BOX_MIN) : side(Math.max(d.w, d.h), RIG_DISC_MIN);
              const hh = d.box ? side(d.h, RIG_BOX_MIN) : w;
              k.width = w + "px";
              k.height = hh + "px";
              k.fontSize = Math.max(18, Math.round(Math.min(w, hh) * 0.58)) + "px";
            }
          }
          art.dataset.scale = s.toFixed(3);
        };
        let seen = "";
        fitWatch = new ResizeObserver(() => {          // the view region's size, never what fit() itself moves
          const size = ui.view.clientWidth + "x" + ui.view.clientHeight;
          if (size !== seen) { seen = size; fit(); }
        });
        fitWatch.observe(ui.view);
        pageFit = fit;
      }
      wrap.appendChild(pane);
      return wrap;
    }

    function rigNotes(p, cls) {
      return h("aside", cls, p.notes.map((x) => h("p", "", x)));
    }

    /* "More below" while rows are out of sight. The notes under the rows are shown when they fit
       and left out when they do not: they never push a row out of view. */
    function more(scroll, pane, notes) {
      const tag = h("p", "rows__more", icon("down"), "More below");
      tag.hidden = true;
      const upd = () => {
        if (notes) {
          notes.hidden = false;
          notes.hidden = scroll.scrollHeight > scroll.clientHeight + 1;
        }
        tag.hidden = scroll.scrollTop + scroll.clientHeight >= scroll.scrollHeight - 6;
      };
      scroll.addEventListener("scroll", upd, { passive: true });
      if (moreWatch) moreWatch.disconnect();
      moreWatch = new ResizeObserver(upd);
      moreWatch.observe(pane);
      if (scroll.firstElementChild) moreWatch.observe(scroll.firstElementChild);
      return tag;
    }

    // ---- Find: the whole rig, narrowed by the filter and by what is typed
    let findInput = null;
    function drawFind(keep) {
      let wrap = keep ? body.querySelector(".find") : null;
      if (!wrap) {
        wrap = h("div", "find");
        const bar = h("div", "find__bar");
        if (RIG_FIND_BOX) {
          findInput = h("input", "find__in");
          findInput.type = "search";
          findInput.autocomplete = "off";
          findInput.spellcheck = false;
          findInput.maxLength = 60;
          findInput.value = st.q;
          findInput.addEventListener("input", () => {
            const v = findInput.value;
            change({ q: v, sel: null, qgrp: v.trim() ? st.qgrp : null }, true);
          });
          findInput.addEventListener("keydown", (e) => {
            if (e.key === "Escape" && findInput.value) { findInput.value = ""; change({ q: "", sel: null, qgrp: null }, true); }
          });
          bar.appendChild(h("label", "find__box", icon("find"), findInput));
        }
        // the two lists Find can show
        const seg = h("div", "seg");
        seg.setAttribute("role", "group");
        seg.setAttribute("aria-label", "List");
        for (const [id, name] of [["controls", "Controls"], ["actions", "Actions"]]) {
          const b = rigButton("seg__b");
          b.dataset.list = id;
          b.append(h("span", "seg__name", name), h("span", "seg__n num", ""));
          b.addEventListener("click", () => { if (st.list !== id) change({ list: id }, true); });
          seg.appendChild(b);
        }
        // no count beside the switch: it carries both counts, and the hint is whole in the four shapes (review T064, F3)
        bar.append(seg, h("span", "find__hint", ""));
        wrap.appendChild(bar);
      }
      const q = st.q.trim();
      const onActions = st.list === "actions";
      if (onActions || q) actWant();
      for (const b of wrap.querySelectorAll(".seg__b")) {
        b.setAttribute("aria-pressed", String(b.dataset.list === st.list));
        b.querySelector(".seg__n").textContent = b.dataset.list === "controls" ? String(M.total)
          : acts.model ? String(acts.model.total.listed) : "";
      }
      wrap.querySelector(".find__hint").textContent = onActions ? "Click an action to open it" : "Click a row to see it on its diagram";
      if (findInput) {
        findInput.placeholder = onActions ? "A word, or a button number" : "A number or a word";
        findInput.setAttribute("aria-label", onActions ? "Find an action" : "Find a control");
      }
      wrap.dataset.list = st.list;
      if (onActions) {
        drawActions(wrap, q);
        return wrap;
      }
      let list = wrap.querySelector(".find__list");
      if (list) {
        list.textContent = "";
      } else {
        for (const n of Array.from(wrap.children).slice(1)) n.remove();
        const pane = h("div", "rows");
        const scroll = h("div", "rows__scroll");
        list = h("div", "find__list");
        scroll.appendChild(list);
        pane.append(scroll, more(scroll, pane, null));
        wrap.appendChild(pane);
      }
      const hits = rigSearch(M.rows, q, M);
      // how many of the rig's controls match what is typed: at the list's head, since the bar has no
      // count (with one the hint was cut: review T064, F3; its round 2 missed "25 of 96")
      if (q && hits.length) list.appendChild(h("p", "find__tally", hits.length + " of " + M.total + (M.total === 1 ? " control" : " controls") +
                                               (hits.length === 1 ? " matches “" : " match “") + q + "”"));
      const section = (title, rows, isLead) => {
        if (!rows.length) return;
        if (title) list.appendChild(h("h3", "cap find__sec" + (isLead ? " find__sec--lead" : ""), title));
        for (const p of M.pages) {
          const mine = rows.filter((r) => r.page === p);
          if (!mine.length) continue;
          list.appendChild(h("section", "fg", h("h4", "cap fg__k", p.devName + " · " + p.title), rigList(mine, st.mode, M, null, !!q)));
        }
      };
      if (RIG_FIND_LEAD && st.mode !== "all") {
        const first = hits.filter((r) => rigLeads(r, st.mode, M));
        const title = st.mode === "flight" ? "Jobs of missile and scan mode" : "Changes in " + st.mode + " mode";
        section(title + " · " + first.length, first, true);
        section(first.length ? "Everything else" : null, hits.filter((r) => first.indexOf(r) < 0), false);
      } else {
        section(null, hits, false);
      }
      if (!hits.length) list.appendChild(h("p", "find__none", "Nothing on the rig matches “" + q + "”"));
      if (q && acts.model) actBridge(list, q);
      return wrap;
    }

    // ---- the game's actions
    function actWant() {
      acts.wanted = true;
      if (!acts.model && !acts.loading && !acts.error && actOnDisk()) actLoad();
    }
    /* Is there a list to fetch? Not while the service says it has none (`has_list` false) and is
       still reading the game's files, or failed to (the list's place says so instead, and a
       fetch would only find no file). Without a word from the service (an older one), there may be. */
    function actOnDisk() {
      const b = heard.block;
      return !b || b.list || b.state === "ready";
    }
    /* One fetch, and one more after ACT_RETRY_MS when it fails; then the plain pane, whose button
       fetches again. A fetch has REQUEST_SECONDS, as the page's other requests do: one with no
       answer by then is not tried again, and the pane says so (review T064). The section is
       redrawn when the answer is in, if Find is still shown. A fetch is made under the service's
       `rev` of that moment; when the service replaced the list while it ran, it is made again. A
       list that comes in keeps the group, the clicked entry and the open action where they are
       still in it, and the key and the text always. */
    function actLoad() {
      const late = (err) => !!err && err.name === "TimeoutError";
      const one = () => fetch("/rig/actions.json", { cache: "no-cache", signal: AbortSignal.timeout(REQUEST_SECONDS * 1000) })
        .then((r) => {
          if (!r.ok) throw new Error("the service answered " + r.status);
          return r.json();
        })
        .then((json) => actModel(json, M));
      acts.error = null;
      acts.rev = heard.block ? heard.block.rev : null;
      acts.loading = one()
        .catch((err) => (late(err) ? Promise.reject(err) : new Promise((ok) => setTimeout(ok, ACT_RETRY_MS)).then(one)))
        .then((model) => { actTake(model); },
              (err) => { acts.model = null;   // a list that could not be fetched again is not shown as if it were current
                         acts.error = late(err) ? "the dashboard service did not answer within " + REQUEST_SECONDS + " s"
                                                : String((err && err.message) || err) || "unknown"; })
        .then(() => {
          acts.loading = null;
          if (actStale()) actLoad();
          else if ((st.page === "find" || KX_PAGE_IDS.has(st.page)) && root.isConnected) draw(true);
        });
    }
    function actTake(X) {
      const has = (id) => id === "ship" || id === "off" || X.groups.some((G) => "g:" + G.id === id && G.actions.length);
      if (!has(st.grp)) st.grp = "ship";
      if (st.qgrp && !has(st.qgrp)) st.qgrp = null;
      if (st.asel && !X.all.some((A) => A.key === st.asel)) st.asel = null;
      acts.model = X;
    }
    /* The service replaced the list since the last fetch was made (its `rev` moved), and there is
       one to fetch. */
    function actStale() {
      const b = heard.block;
      return acts.wanted && !acts.loading && (acts.model !== null || acts.error !== null) && !!b && b.rev !== acts.rev && actOnDisk();
    }
    /* A message: what the service says now. A new `rev` fetches the list again; a list the service
       now has, and the page was waiting for, is fetched; else only what the service's word changes
       on the page is drawn again: the source line and the notices, or the pane in the list's place. */
    function actHear(now) {
      const was = actWord();
      heard = now;
      if (actStale() || acts.wanted && !acts.model && !acts.error && !acts.loading && actOnDisk()) {
        actLoad();
      } else if (actWord() !== was && KX_PAGE_IDS.has(st.page) && root.isConnected) {
        draw(true);
      } else if (actWord() !== was && st.page === "find" && st.list === "actions" && root.isConnected) {
        const wrap = body.querySelector(".find");
        if (wrap && acts.model && wrap.dataset.phase === "ready") actStatus(wrap);
        else draw(true);
      }
    }
    // what the service's word and the game's build change on the page
    function actWord() {
      const b = heard.block;
      return JSON.stringify(b ? [b.state, b.list, b.reason, heard.version] : [null, heard.version]);
    }

    /* The bridge from Controls: what was typed, among the game's actions (ship and seat ones first). */
    function actBridge(list, q) {
      const tokens = actTokens(q);
      const hits = acts.model.all.filter((A) => actMatches(A, tokens));
      if (!hits.length) return;
      hits.sort((a, b) => (a.g.part === 3) - (b.g.part === 3));
      const go = rigButton("pbtn ar__go", "Show in Actions");
      go.addEventListener("click", () => change(ACT_BRIDGED, true));
      list.appendChild(h("h3", "cap find__sec find__sec--lead ar__bridge",
                         h("span", "ar__bridge-t", "The game's actions · " + hits.length + " match · " +
                           hits.filter((A) => A.state === "unbound").length + " not bound"), go));
      const ol = h("ol", "rr-list rr-list--wide ar-list");
      for (const A of hits.slice(0, ACT_BRIDGE_ROWS)) ol.appendChild(actRow(A, false, true));
      list.appendChild(h("section", "ag ag--bridge", ol));
    }

    /* The list's place while there is no list (Find's Actions and the four "Off the rig" pages): "Reading
       the game's actions…" while it is fetched or the service is still reading the game's files for a
       first list; a pane when the fetch failed (Try again), or when the service could not make one. */
    function actPane(phase, b) {
      if (phase === "fail") {
        const again = rigButton("pbtn", "Try again");
        again.addEventListener("click", () => { acts.error = null; actLoad(); draw(true); });
        return h("div", "rig__fail frame act__pane", h("p", "rig__fail-t", "The game's actions could not be read"),
                 h("p", "rig__fail-sub", "The list could not be loaded (" + acts.error + ")."), again);
      }
      if (phase.startsWith("none")) {
        const why = actReason(b.reason);
        return h("div", "rig__fail frame act__pane act__pane--none", h("p", "rig__fail-t", "The game's actions could not be read"),
                 h("p", "rig__fail-sub", why.charAt(0).toUpperCase() + why.slice(1) + "."),
                 h("p", "rig__fail-sub", ACT_NEXT_START));
      }
      return h("p", "rig__wait act__pane", "Reading the game's actions…");
    }

    /* ---- Off the rig (plan T781 §4.11 surface 5, stage P3; KY-V23 to KY-V25): the complete lists of
       actions.json's `lists`. A page's own tab's second line (kxTabs): its count once the list is read; before that, and
       for a list with no `lists` or made before the keys were read, an empty line (its box kept). */
    function kxCount(id) {
      const X = acts.model, L = X && X.meta.saved ? X.lists : null;
      if (!L) return "\u00a0";
      const n = (l) => (l ? l.items.length : 0);
      if (id === "kx:kb") {
        const k = KX_ACTS.filter(([a]) => n(L.activities.get(a))).length;
        return k + (k === 1 ? " list" : " lists");
      }
      if (id === "kx:tools") {
        const k = KX_FAMS.filter((f) => n(L.contexts.get("tool." + f))).length;
        return k + (k === 1 ? " tool" : " tools");
      }
      const l = L.contexts.get(id === "kx:ground" ? "ground" : "foot");
      return String(l ? l.total : 0);
    }
    /* One of the four pages: a bare page of panes at the section's own 18 px, never stepped, scrolling
       inside the section when taller than its room (KY-V24). Each state in words: the list's place as
       Find says it until there is a list; "?" for a list made before the keys were read; "No lists in
       this actions list"; a pane with "None" for a list of no items. The page is drawn in a guard of
       its own: a malformed list leaves the page in its words and the section standing (KY-V28). */
    function drawKeys(id) {
      const page = h("div", "rig__body rig__body--bare kx-page");
      page.dataset.page = id;
      const wrap = h("div", "kx-body");                // what scrolls; the page's own tabs stay above it
      page.append(kxTabs(id), wrap);
      const X = acts.model, b = heard.block;
      if (!X) {
        const noList = !acts.error && !acts.loading && !!b && b.state === "failed" && !actOnDisk();
        wrap.appendChild(actPane(acts.error ? "fail" : noList ? "none " + b.reason : "wait", b));
        return page;
      }
      const said = (big, small) => h("div", "kx-pane kx-pane--q frame", h("p", "hands__q", big, small ? h("small", "", small) : null));
      if (!X.meta.saved) {
        wrap.appendChild(said("?", "This list was made before the keys were read"));
        return page;
      }
      if (!X.lists) {
        wrap.appendChild(said("No lists in this actions list", null));
        return page;
      }
      const panes = guarded("off the rig: " + id, () => kxPanes(id, X));
      wrap.append(...(panes || [said("No lists in this actions list", null)]));
      return page;
    }
    /* The page's own tabs, the four (the user's choice of Dec 14, DECISIONS RG-9), in the head's tabs'
       look: each with its count line once the list is read (kxCount), before that its box kept. */
    function kxTabs(id) {
      const nav = h("nav", "kx-tabs");
      nav.setAttribute("aria-label", "Off the rig");
      const row = h("div", "tabs__row");
      row.setAttribute("role", "tablist");
      for (const [pid, name] of KX_PAGES) {
        const b = rigButton("tab");
        b.setAttribute("role", "tab");
        b.setAttribute("aria-selected", String(pid === id));
        b.dataset.page = pid;
        b.append(h("span", "tab__name", name), h("span", "tab__n num", kxCount(pid)));
        b.addEventListener("click", () => { if (st.page !== pid) change({ page: pid, sel: null }); });
        row.appendChild(b);
      }
      nav.appendChild(row);
      return nav;
    }
    function kxPanes(id, X) {
      const L = X.lists, tags = X.meta.tags;
      if (id === "kx:kb") return KX_ACTS.map(([a, title]) => kxPane(title, [[null, L.activities.get(a)]], tags));
      if (id === "kx:tools") {
        const names = (f) => {
          const out = [];
          for (const t of L.tools) {
            if (t.family === f) out.push(t.name);
            for (const x of t.heads) if (x.family === f) out.push(x.name);
          }
          return out;
        };
        return [kxPane("Hand tools", KX_FAMS.map((f) => {
          const l = L.contexts.get("tool." + f), ns = names(f);
          return [(l && l.title || f) + (ns.length ? " · " + ns.join(", ") : ""), l];
        }), tags)];
      }
      const name = id === "kx:ground" ? "Ground vehicle" : "On foot";
      const l = L.contexts.get(id === "kx:ground" ? "ground" : "foot");
      if (!l) return [kxPane(name, [[null, null]], tags)];
      // the items with a controller input first, then the rest, each part in the list's order
      const pad = (it) => it.inputs.some((I) => I.dev === "pad" && !I.cleared);
      const items = l.items.filter(pad).concat(l.items.filter((it) => !pad(it)));
      return [kxPane((l.title || name) + " · " + l.total + (l.total === 1 ? " action" : " actions"), [[null, { items: items }]], tags)];
    }
    /* A pane: a cap title, then each group (a sub-head when it has one) of rows, the job at the left and
       the presses at the right, P1's list rows; a group of no items: a quiet "None". A key two actions
       of the pane hold (the same `dev` and `raw`) is shared, its tag boxed on both rows (KY-V25). */
    function kxPane(title, groups, tags) {
      const holders = new Map();
      for (const [, l] of groups) {
        for (const it of (l ? l.items : [])) {
          for (const I of it.inputs) {
            if (I.cleared || !I.raw) continue;
            const k = I.dev + " " + I.raw;
            if (!holders.has(k)) holders.set(k, new Set());
            holders.get(k).add(it.key);
          }
        }
      }
      const box = h("section", "kx-pane frame", h("h2", "ctl__title cap", h("span", "", title)));
      for (const [sub, l] of groups) {
        const items = l ? l.items : [];
        const g = h("div", "kx-g", sub ? h("h3", "ctl__sub cap", h("span", "", sub)) : null);
        if (!items.length) g.appendChild(h("p", "kx-none", "None"));
        else {
          g.appendChild(h("dl", "ctl__list", items.map((it) => {
            const ps = it.inputs.map((I) => kxPress(I, it.act, tags, !I.cleared && !!I.raw && holders.get(I.dev + " " + I.raw).size > 1));
            return h("div", "ctl__item ctl__item--x", h("dt", "", it.label), h("dd", "", guarded("off the rig row", () => keyLine(ps))));
          })));
        }
        box.appendChild(g);
      }
      return box;
    }

    /* The Actions list: the state keys and the source line, the notices, the rail, the rows. In
       the list's place, until there is one: "Reading the game's actions…" while it is
       fetched or the service is still reading the game's files for a first list; a pane when the
       service could not make one (no button: the page cannot start the step), or when the fetch
       failed (Try again). */
    function drawActions(wrap, q) {
      const X = acts.model, b = heard.block;
      const noList = !X && !acts.error && !acts.loading && !!b && b.state === "failed" && !actOnDisk();
      const phase = X ? "ready" : acts.error ? "fail" : noList ? "none " + b.reason : "wait";
      let top = wrap.querySelector(".act__top"), notes = wrap.querySelector(".act__notes"),
          rail = wrap.querySelector(".rail"), listEl = wrap.querySelector(".act__list");
      if (wrap.dataset.phase !== phase || !(X ? top && notes && rail && listEl : wrap.querySelector(".act__pane"))) {
        for (const n of Array.from(wrap.children).slice(1)) n.remove();
        wrap.dataset.phase = phase;
        if (phase !== "ready") {
          wrap.appendChild(actPane(phase, b));
          return;
        }
        top = h("div", "act__top");
        notes = h("div", "act__notes");
        rail = h("nav", "rail");
        rail.setAttribute("aria-label", "The game's groups");
        const pane = h("div", "rows");
        const scroll = h("div", "rows__scroll");
        listEl = h("div", "act__list");
        scroll.appendChild(listEl);
        pane.append(scroll, more(scroll, pane, null));
        wrap.append(top, notes, h("div", "act__cols", rail, pane));
      }
      if (phase !== "ready") return;
      const tokens = actTokens(q);
      const hit = (A) => !tokens.length || actMatches(A, tokens);
      const entryGroups = (id) => (id === "ship" ? X.parts[1] : id === "off" ? X.parts[3]
        : X.groups.filter((G) => "g:" + G.id === id && G.actions.length));
      // what is in view: the chosen entry; with text typed, every group's matches (or the entry clicked)
      const cur = tokens.length ? st.qgrp : st.grp;
      const groups = tokens.length && !st.qgrp ? X.parts[1].concat(X.parts[2], X.parts[3]) : entryGroups(cur);
      const inView = [];
      for (const G of groups) for (const A of G.actions) if (hit(A)) inView.push(A);
      const n = actCount(inView);
      const key = st.key === "new" && !X.total.new ? "all" : st.key;
      const keep = (A) => key === "all" || (key === "new" ? A.isNew : A.state === key);

      // the keys and the source line: one wrapping row
      top.textContent = "";
      const keys = h("div", "act__keys");
      keys.setAttribute("role", "group");
      keys.setAttribute("aria-label", "State");
      for (const [id, name] of ACT_KEYS) {
        if (id === "new" && !X.total.new) continue;
        const b = rigButton("akey");
        b.dataset.key = id;
        b.setAttribute("aria-pressed", String(key === id));
        add(b, [id === "bound" || id === "unbound" ? h("span", "akey__sw akey__sw--" + (id === "bound" ? "bound" : "none")) : null,
                h("span", "akey__name", name), h("span", "akey__n num", String(id === "all" ? n.listed : n[id]))]);   // add() skips null; append() writes "null"
        b.addEventListener("click", () => { if (st.key !== id) change({ key: id, asel: null }, true); });
        keys.appendChild(b);
      }
      top.appendChild(keys);
      actStatus(wrap);

      drawRail(rail, X, tokens, hit, cur);

      // the list
      const view = JSON.stringify([cur, key, q, !!tokens.length && !st.qgrp]);
      const scroll = listEl.parentNode;
      if (listEl.dataset.view !== view) {
        listEl.dataset.view = view;
        scroll.scrollTop = 0;
      }
      listEl.textContent = "";
      if (!tokens.length && cur === "off") {
        const off = X.parts[3], o = actCount([].concat(...off.map((G) => G.actions)));
        listEl.appendChild(h("p", "ar__why", "On foot, E.V.A., ground vehicles, menus and spectator are played on the gamepad: the rig " +
          "binds nothing there, by design. They are listed so the whole game is in one place: " + o.listed + " actions in " + off.length +
          " groups. " + (o.stock + o.cleared) + " of them touch the stick: " + o.cleared + " game defaults the profile clears and " +
          o.stock + " it leaves live."));
      }
      let drawn = 0;
      for (const G of groups) {
        const rows = G.actions.filter((A) => hit(A) && keep(A));
        if (!rows.length && (groups.length > 1 || tokens.length)) continue;
        drawn += rows.length;
        const ag = h("section", "ag" + (G.part === 3 ? " ag--off" : ""));
        const touch = G.n.stock + G.n.cleared;
        ag.appendChild(h("h3", "cap find__sec ar__sec", h("span", "ar__sec-t", G.name, G.sub ? h("span", "ar__sub", " · " + G.sub) : null),
                         h("span", "ar__sec-n num", G.part === 3 ? G.n.listed + " actions" + (touch ? " · " + touch + " touch the stick" : "")
                           : G.n.bound + " of " + G.n.listed + " bound"),
                         h("span", "ar__sec-m", G.part === 3 ? "On the gamepad: the rig binds nothing here" : actModesLine(G, M))));
        for (const s of ACT_ORDER[G.part === 3 ? "off" : "ship"]) {
          const mine = rows.filter((A) => A.state === s);
          if (!mine.length) continue;
          ag.appendChild(h("h4", "cap fg__k ar__k", ACT_SECTION[s] + " · " + mine.length));
          const ol = h("ol", "rr-list rr-list--wide ar-list");
          for (const A of mine) ol.appendChild(actRow(A, st.asel === A.key, false));
          ag.appendChild(ol);
        }
        if (!rows.length) {
          ag.appendChild(h("p", "find__none", key === "all" ? "Nothing in this group is listed" : "Nothing in this group is " + ACT_EMPTY[key]));
        }
        listEl.appendChild(ag);
      }
      if (!drawn) actNone(listEl, X, q, tokens, hit, inView, groups, cur, key);
      // what the game no longer has since the build before: a quiet line at the foot of All
      // ship groups, its labels in the tooltip. It counts every group's (the line is the list's only
      // word on them), and says so: under All ship groups a bare count read as theirs (review T133, F5)
      const gone = X.meta.removed;
      if (!tokens.length && cur === "ship" && gone.length) {
        const line = h("p", "ar__gone", "Gone from the game since " + (X.meta.previous ? "build " + X.meta.previous : "the build before") + ": " +
                       gone.length + (gone.length === 1 ? " action" : " actions") + ", in every group");
        line.title = gone.slice(0, ACT_GONE_TIP).map((x) => x.label + (x.group ? " (" + x.group + ")" : "")).join(", ") +
                     (gone.length > ACT_GONE_TIP ? ", and " + (gone.length - ACT_GONE_TIP) + " more" : "");
        listEl.appendChild(line);
      }
    }
    /* An empty list says why: no match at all, matches elsewhere than the entry clicked, matches in
       another state than the key's, or nothing listed (review T064, F1 and F6). */
    function actNone(listEl, X, q, tokens, hit, inView, groups, cur, key) {
      let none = null;
      if (tokens.length) {
        const all = X.all.filter(hit);
        const match = (k) => k + (k === 1 ? " action matches “" : " actions match “") + q + "”";
        // one match is "it", and says its own state: "it is not not bound" would read wrong
        if (!all.length) none = "No action of the game matches “" + q + "”";
        else if (!inView.length) none = match(all.length) + (all.length === 1 ? ", but it is not in " : ", none of them in ") + actEntryName(X, cur);
        else if (inView.length > 1) none = match(inView.length) + ", but none of them is " + (ACT_EMPTY[key] || "listed");
        else if (key === "new") none = match(1) + ", but it is not " + ACT_EMPTY.new;
        else none = match(1) + ", and it is " + ACT_EMPTY[inView[0].state];
      } else if (groups.length > 1) {
        none = "Nothing in these groups is " + (ACT_EMPTY[key] || "listed");
      } else if (!groups.length) {
        none = "The list holds no action " + (cur === "ship" ? "in a ship group" : cur === "off" ? "on the gamepad" : "in this group");
      }
      if (none) listEl.appendChild(h("p", "find__none", none));
    }
    /* The source line, right of the keys, and the notices under them: from the
       list and the service's last word. Drawn with the keys, and alone when only that word
       changed. One line, in this order of precedence: the service is checking the list; it could
       not check it ("Not checked"); the running game is another build ("Out of date": not said
       while the list is being checked, when its "checked again when the service next starts" would
       not be true); else the build, and "kept" when the game's files were not read. Amber and red
       come only with their triangle and octagon and a sentence. */
    function actStatus(wrap) {
      const X = acts.model, b = heard.block;
      const top = wrap.querySelector(".act__top"), notes = wrap.querySelector(".act__notes");
      const busy = !!b && (b.state === "checking" || b.state === "building");
      const failed = !!b && b.state === "failed";
      const stale = !busy && !!heard.version && heard.version !== X.meta.build;
      const build = X.meta.build ? " · build " + X.meta.build : "";
      const day = /^\d{4}-\d{2}-\d{2}$/.test(X.meta.generated) ? rigWhen(X.meta.generated) + ", " + X.meta.generated.slice(0, 4) : "";
      let text = "Game files" + build + (X.meta.kept ? " · kept" : ""), warn = false;
      let tip = (X.meta.source || "Read from the game's own files.") + (day ? " The list was built on " + day + "." : "");
      if (busy) {
        text = "Checking against the game's files…";
        tip = "The dashboard's service is checking this list against the game's files, MOZA.xml and the rig reference's data. " +
              "Until it is done, this is the list it has.";
      } else if (failed) {
        text = "Not checked" + build;
        warn = true;
      } else if (stale) {
        text = "Out of date" + build;
        warn = true;
      } else if (X.meta.kept) {
        tip = "The game's files could not be read when this list was last built, so its part from the game was kept from the list " +
              "before. They are read again when the dashboard's service next starts.";
      }
      const src = h("p", "act__src" + (warn ? " act__src--warn" : ""), warn ? icon("warn") : null, text);
      src.title = tip;
      const old = top.querySelector(".act__src");
      if (old) old.replaceWith(src);
      else top.appendChild(src);
      notes.textContent = "";
      const note = (kind, kids) => h("div", "act__note act__note--" + kind, icon(kind === "bad" ? "stop" : "warn"), h("p", "act__note-t", kids));
      if (failed) {
        notes.appendChild(note("warn", "The list could not be checked when the dashboard started: " + actReason(b.reason) + ". " +
          (X.meta.build ? "This is the list read from build " + X.meta.build + (day ? " on " + day : "") : "This is the last list that was read") + "."));
      }
      if (stale) {
        notes.appendChild(note("warn", "The game is now build " + heard.version + ". This list was read from " +
          (X.meta.build ? "build " + X.meta.build : "another build") + ": actions may have been added, renamed or removed since. " +
          "It is checked again when the dashboard's service next starts."));
      }
      for (const P of X.meta.problems) notes.appendChild(note("bad", actProblem(P)));
    }
    function actReason(word) {
      return ACT_REASON.get(word) || ACT_REASON.get("error");
    }

    /* A rail entry's name, as the rail shows it. */
    function actEntryName(X, id) {
      if (id === "ship") return "All ship groups";
      if (id === "off") return "On foot, ground, menus";
      const G = X.groups.find((x) => "g:" + x.id === id);
      return G ? G.name + (G.sub ? " · " + G.sub : "") : "this group";
    }

    /* The rail: the game's groups in three parts. */
    function drawRail(rail, X, tokens, hit, cur) {
      const top = rail.scrollTop;
      rail.textContent = "";
      const typing = tokens.length > 0;
      const matches = (gs) => gs.reduce((k, G) => k + G.actions.filter(hit).length, 0);
      const entry = (id, name, sub, count, share, dim, cls) => {
        const b = rigButton("rail__b" + (dim ? " rail__b--dim" : "") + (cls ? " " + cls : ""));
        b.dataset.entry = id;
        if (cur === id) b.setAttribute("aria-current", "true");
        const nm = h("span", "rail__name", name, sub ? h("span", "rail__sub", " · " + sub) : null);
        nm.title = name + (sub ? " · " + sub : "");
        b.append(nm, h("span", "rail__n num", count));
        if (share !== null && !dim) {
          const bar = h("span", "rail__bar");
          bar.style.setProperty("--fill", Math.round(share * 1000) / 10 + "%");
          b.appendChild(bar);
        }
        b.addEventListener("click", () => {
          if (typing) change({ qgrp: st.qgrp === id ? null : id, asel: null }, true);
          else if (st.grp !== id) change({ grp: id, asel: null, fold: st.fold || /^g:/.test(id) && X.parts[3].some((G) => "g:" + G.id === id) }, true);
        });
        rail.appendChild(b);
        return b;
      };
      const share = (n) => (n.listed ? n.bound / n.listed : 0);
      const counted = (gs, n) => (typing ? String(matches(gs)) : n.bound + " / " + n.listed);
      // 1. in a ship
      rail.appendChild(h("h3", "cap rail__k", typing ? "Matches" : "In a ship · bound / all"));
      const ship = actCount([].concat(...X.parts[1].map((G) => G.actions)));
      entry("ship", "All ship groups", "", counted(X.parts[1], ship), share(ship), typing && !matches(X.parts[1]), "rail__b--all");
      for (const G of X.parts[1]) {
        entry("g:" + G.id, G.name, G.sub, counted([G], G.n), share(G.n), actDead(G, st.mode, M) || typing && !matches([G]), "");
      }
      // 2. other seats and cameras, and groups new in this build
      if (X.parts[2].length) {
        rail.appendChild(h("h3", "cap rail__k", "Other seats and cameras"));
        for (const G of X.parts[2]) {
          const b = entry("g:" + G.id, G.name, G.sub, counted([G], G.n), share(G.n), typing && !matches([G]), "");
          if (G.scope === "new") b.querySelector(".rail__name").appendChild(h("span", "rail__tag", "New"));
        }
      }
      // 3. on the gamepad: one entry, its groups folded away at first
      if (X.parts[3].length) {
        rail.appendChild(h("h3", "cap rail__k", "On the gamepad, not the rig"));
        const off = actCount([].concat(...X.parts[3].map((G) => G.actions)));
        entry("off", "On foot, ground, menus", "", String(typing ? matches(X.parts[3]) : off.listed), null,
              typing && !matches(X.parts[3]), "rail__b--all");
        const open = st.fold || typing;
        if (!typing) {
          const fold = rigButton("rail__b rail__more");
          fold.append(icon("down", open ? "rail__up" : ""), h("span", "rail__name", (open ? "Hide" : "Show") + " its " + X.parts[3].length + " groups"));
          fold.setAttribute("aria-expanded", String(open));
          // hiding them while one of them is chosen chooses the entry that holds them (review T064, F6)
          fold.addEventListener("click", () => change({ fold: !st.fold, grp: st.fold && X.parts[3].some((G) => "g:" + G.id === st.grp) ? "off" : st.grp }, true));
          rail.appendChild(fold);
        }
        if (open) {
          for (const G of X.parts[3]) entry("g:" + G.id, G.name, G.sub, String(typing ? matches([G]) : G.n.listed), null, typing && !matches([G]), "rail__b--off");
        }
      }
      rail.scrollTop = top;
      /* The rail moves only for a reason of its own: the chosen entry changed (it is brought into
         sight, with its part's caption when it is the part's first), or the fold line was clicked
         (it stays in sight, and the groups it showed as far as they fit). A key, a row, the mode
         filter or a fetch leaves a rail the user scrolled where it is (review T064, F2). */
      const was = rail.dataset.cur, wasFold = rail.dataset.fold;
      rail.dataset.cur = cur || "";
      rail.dataset.fold = String(!!st.fold);
      let a = null;
      const z = drawnScale(), b = rail.getBoundingClientRect();
      const chosen = rail.querySelector('[aria-current="true"]');
      const line = rail.querySelector(".rail__more");
      if (was !== rail.dataset.cur && chosen) {
        const cap = chosen.previousElementSibling && chosen.previousElementSibling.matches(".rail__k") ? chosen.previousElementSibling : null;
        a = { top: (cap || chosen).getBoundingClientRect().top, bottom: chosen.getBoundingClientRect().bottom };
      } else if (wasFold !== undefined && wasFold !== rail.dataset.fold && line) {
        const last = st.fold ? rail.lastElementChild : line;
        a = { top: line.getBoundingClientRect().top, bottom: last.getBoundingClientRect().bottom };
      }
      if (a && a.bottom > b.bottom) rail.scrollTop += Math.min(a.bottom - b.bottom, a.top - b.top) / z;
      else if (a && a.top < b.top) rail.scrollTop -= (b.top - a.top) / z;
    }

    /* An action's row: the control's label in the badge, the game's label, the
       device and the place in the hint, its mark; opened, its lines. In the bridge the
       hint starts with the group's name. */
    function actRow(A, opened, bridge) {
      const r = A.row, G = A.g;
      const li = h("li", "rr ar ar--" + A.state + (G.part === 3 ? " ar--off" : "") + (opened ? " rr--sel" : ""));
      li.dataset.act = A.key;
      const dev = (rr) => rr.page.devName;
      let badge, hint = "";
      if (A.state === "bound" && r) {
        badge = h("b", "rr__n" + (/^\d{1,2}$/.test(r.label) ? "" : " rr__n--wide"), rigDashes(r.label));
        hint = dev(r) + " · " + rigWhere(r.where);
      } else if (A.state === "bound") {                // a bound input no rig row carries
        const dn = /^(js\d+)_(.*)$/.exec(A.input);
        badge = h("b", "rr__n rr__n--wide ar__n--stock", dn ? dn[2].replace(/^button/, "") : "?");
        hint = (dn && M.devName[dn[1]] ? M.devName[dn[1]] + " · " : "") + actInput(A.input) + ", which the rig reference has no control for";
      } else if (A.state === "stock") {
        badge = h("b", "rr__n rr__n--wide ar__n--stock", r ? rigDashes(r.label) : (/^(js\d+)_/.exec(A.input) || ["", "js1"])[1]);
        hint = "game default, still live · " + (r ? dev(r) + " · " + rigWhere(r.where) : actInput(A.input));
      } else if (A.state === "cleared") {
        badge = h("b", "rr__n ar__n--cleared", icon("x"), h("span", "sw__sr", "cleared"));
        hint = "game default removed · " + (r ? dev(r) + " " + rigDashes(r.label) + " · " + rigWhere(r.where) : actInput(A.input));
      } else {
        badge = h("b", "rr__n ar__n--none", "–");
        hint = actKeyHint(A, !!(acts.model && acts.model.meta.saved));
      }
      li.appendChild(badge);
      const job = actJob(A);
      const tags = [];
      if (job && job.press) tags.push(job.press);
      if (A.mode === "delayed_press" && tags.indexOf("hold") < 0) tags.push("hold");
      const name = h("span", "rr__f", A.label, A.dup ? h("span", "ar__code", " · " + A.id) : null);
      name.title = A.label + (A.dup ? " · " + A.id : "");
      const nm = h("span", "ar__nm", name, tags.map((x) => h("span", "rr__tag", x)),
                   A.isNew ? h("span", "rr__tag ar__new", "New") : null,
                   A.hidden ? h("span", "rr__tag", "no menu name") : null,
                   A.slot ? h("span", "rr__tag", "slot kept empty") : null);
      if (bridge) hint = G.name + (hint ? " · " + hint : "");
      const hn = hint ? h("span", "rr__h", hint) : null;
      if (hn) hn.title = hint;
      li.appendChild(h("div", "rr__l", nm, hn));
      const mk = job ? rigMark(job.status, job.when, false, false) : null;
      if (mk) li.appendChild(mk);
      if (opened) for (const line of actLines(A)) li.appendChild(line);
      return li;
    }

    function actLine(cap, ...kids) {
      return h("div", "rr__v ar__v", h("span", "rr__t", cap), ...kids);
    }
    const actText = (text, quiet) => h("span", "rr__vt" + (quiet ? " ar__quiet" : ""), text);

    /* An opened action: what it is, how it is fired, the game's defaults, its name for MOZA.xml,
       what the rig does with it, and room for it when nothing is bound. */
    function actLines(A) {
      const X = acts.model, out = [];
      out.push(actLine("What", A.desc ? actText(A.desc) : actText("The game gives no description", true)));
      let press;
      if (A.act) {
        const words = X.meta.activation.get(A.act);
        press = A.act + (words ? ": " + words : "");
        if (A.analog) press += ". It also takes an analog value (an axis).";
      } else {
        press = "The game's file gives it no press, hold or release trigger." + (A.analog ? " It takes an analog value (an axis)." : "");
      }
      if (A.mode) press += " · the profile sets " + A.mode;
      out.push(actLine("Press", actText(press)));
      // stage P3 (KY-V26): the keyboard, mouse and controller presses in force, the user's changes marked
      // (a list made before the keys were read: "?"); the stick's stock default on a line of its own
      const keys = X.meta.saved ? guarded("keys line", () => keyLine(A.inputs.map((I) => kxPress(I, A.act, X.meta.tags, false)))) : null;
      out.push(actLine("Keys", keys || (X.meta.saved ? actText("none on keyboard, mouse or controller", true) : actText("?", true))));
      if (A.keys.js.length) out.push(actLine("Stick default", actText("joystick " + A.keys.js.join(", "))));
      out.push(actLine("Name", h("span", "rr__vt ar__code", A.g.id + " / " + A.id)));
      if (A.state === "bound") {
        out.push(actLine("On the rig", A.row ? h("span", "rr__chips", actChip(A.row, ""))
          : actText("MOZA.xml binds it to " + actInput(A.input) + ", which the rig reference has no control for.")));
      } else if (A.state === "stock") {
        const n = A.with.length;
        out.push(actLine("On the rig", h("span", "rr__chips", A.row ? actChip(A.row, "") : null,
          h("span", "rchip__note ar__says", n ? "MOZA.xml binds " + n + " action" + (n > 1 ? "s" : "") + " to the same input. " +
            (n > 1 ? "Each fires where its group is live, and this one with them." : "Both fire where both groups are live.")
            : "The game's default, which MOZA.xml leaves in place."))));
      } else if (A.state === "cleared") {
        out.push(actLine("On the rig", h("span", "rr__chips", A.row ? actChip(A.row, "") : null,
          h("span", "rchip__note ar__says", "MOZA.xml removes this game default and binds nothing to the action."))));
      } else if (A.slot) {
        out.push(actLine("On the rig", actText("MOZA.xml keeps this action's joystick slot empty.")));
      }
      if (A.state === "unbound") for (const line of actRoom(A)) out.push(line);
      return out;
    }

    /* Room: the file's `room` for the action's group, drawn as it is. The
       page adds nothing to it: "free" is the file's, a `maybe` is "not known". */
    function actRoom(A) {
      const G = A.g, R = G.room;
      if (G.part === 3 || !R) return [actLine("Room", actText(ACT_OFF_ROOM, true))];
      const out = [];
      const sides = [];
      if (A.press) sides.push(["button", "buttons", R.buttons]);
      if (A.analog) sides.push(["axis", "axes", R.axes]);
      const unsaid = !sides.length;
      if (unsaid) sides.push(["button", "buttons", R.buttons]);
      const every = !!G.modes && G.modes.live.length === M.modes.length;
      let say;
      if (!R.known) say = "The rig's tables do not say in which operator modes this group is live, so only a control with nothing bound is sure.";
      else if (every) say = "This group is live in every operator mode, so a control has to do nothing in all " + actNumber(M.modes.length) + ".";
      else {
        say = "This group is live in " + actNames(G.modes.live, M) + " mode" + (G.modes.live.length > 1 ? "s" : "") +
          (G.modes.unknown.length ? " (not known: " + G.modes.unknown.map((id) => M.modeName[id] || id).join(", ") + ")" : "") + ".";
      }
      out.push(actLine("Room", actText((unsaid ? "The game's file does not say how this action is fired. " : "") + say)));
      const two = sides.length > 1;
      for (const [one, many, side] of sides) {
        const word = (n) => (two ? " " + (n === 1 ? one : many) : "");
        const idle = side.free.filter((r) => !r.unbound), empty = side.free.filter((r) => r.unbound);
        if (R.known) {
          if (idle.length) out.push(actLine(idle.length + word(idle.length) + " idle there", actChips(idle, () => "", false)));
          else out.push(actLine("Idle" + word(2), actText("No bound " + one + " is idle " + (every ? "in every mode" : "there"), true)));
        }
        if (empty.length) out.push(actLine(empty.length + word(empty.length) + " unbound", actChips(empty, (r) => r.text, true)));
        if (R.known && side.maybe.length) {
          const rows = side.maybe.map((m) => m.row), why = new Map(side.maybe.map((m) => [m.row, m.modes]));
          out.push(actLine(side.maybe.length + word(side.maybe.length) + " not known",
                           actChips(rows, (r) => "in " + actNames(why.get(r) || [], M), true)));
        }
      }
      return out;
    }
    /* Chips grouped by device, each run under the device's name. */
    function actChips(rows, note, col) {
      const box = h("span", "rr__chips" + (col ? " rr__chips--col" : ""));
      const order = M.pages.map((p) => p.device);
      const sorted = rows.slice().sort((a, b) => order.indexOf(a.page.device) - order.indexOf(b.page.device));
      let dev = null;
      for (const r of sorted) {
        if (r.page.device !== dev) {
          dev = r.page.device;
          box.appendChild(h("span", "cap rchip__dev", r.page.devName));
        }
        box.appendChild(actChip(r, note(r)));
      }
      return box;
    }
    /* A control as a chip: its label, where it is (and why it is listed); a click opens its page. */
    function actChip(r, note) {
      const b = rigButton("rchip");
      b.dataset.row = r.id;
      add(b, [h("span", "rchip__n num" + (/^\d{1,2}$/.test(r.label) ? "" : " rchip__n--wide"), rigDashes(r.label)),
              h("span", "rchip__w", rigWhere(r.where)), note ? h("span", "rchip__note", note) : null]);
      b.title = r.page.devName + " · " + r.page.title + " · " + (r.unbound ? "nothing bound" : r.text);
      return b;
    }

    /* A click in the Actions list or the bridge: a chip opens its control's page; a row opens in
       place, or, from the bridge, on Actions. Returns true when the click was the list's. */
    function actClick(e) {
      const chip = e.target.closest(".rchip");
      if (chip) {
        const r = rowById.get(chip.dataset.row);
        if (r && !notTaken(e, drawnAt)) change({ page: r.page.id, sel: r.id });
        return true;
      }
      const li = e.target.closest(".ar");
      if (!li) return false;
      if (notTaken(e, drawnAt)) return true;
      if (actSelecting(li)) return true;     // a drag that selected text in the row (its internal name): not a click
      const key = li.dataset.act;
      if (st.list !== "actions") change(Object.assign({ asel: key }, ACT_BRIDGED), true);
      else change({ asel: st.asel === key ? null : key }, true);
      const open = st.asel && body.querySelector(".ar.rr--sel");
      const sc = open && open.closest(".rows__scroll");
      if (sc) {                              // the opened row in sight, without moving the page
        const z = drawnScale(), a = open.getBoundingClientRect(), b = sc.getBoundingClientRect();
        if (a.bottom > b.bottom) sc.scrollTop += Math.min(a.bottom - b.bottom, a.top - b.top) / z;
        else if (a.top < b.top) sc.scrollTop -= (b.top - a.top) / z;
      }
      return true;
    }

    let drawnAt = 0, drawnPage = null;                 // drawnPage: the page the last draw() showed
    function draw(keepFind) {
      drawnAt = Date.now();
      if (fitWatch) { fitWatch.disconnect(); fitWatch = null; }
      pageFit = null;
      const same = st.page === drawnPage, rtop = root.scrollTop;
      drawHead();
      const kxOn = KX_PAGE_IDS.has(st.page);
      root.dataset.page = st.page === "find" ? "find" : kxOn ? "keys" : "part";
      root.dataset.mode = st.mode;
      if (kxOn) {                                      // stage P3: no diagram, so nothing of fit() or `layouts`
        root.classList.remove("rig--scroll");
        st.arr = null;
        st.gave = false;
        actWant();                                     // asked for as Find asks: on the page's first showing
        st.kx = st.page;                               // the page the head's "Off the rig" tab opens next
        const sc = same ? body.querySelector(".kx-body") : null;
        const top = sc ? sc.scrollTop : 0;
        body.textContent = "";
        body.appendChild(drawKeys(st.page));
        body.querySelector(".kx-body").scrollTop = top;
        if (!same) root.scrollTop = 0;
      } else if (st.page === "find") {
        root.classList.remove("rig--scroll");            // a part's layout (fit() in drawPage)
        st.arr = null;
        st.gave = false;
        const page = drawFind(keepFind);
        if (!page.isConnected) { body.textContent = ""; body.appendChild(page); }
        if (!same) root.scrollTop = 0;
      } else {
        const p = M.pages.find((x) => x.id === st.page) || M.pages[0];
        st.page = p.id;
        body.textContent = "";
        body.appendChild(drawPage(p));
        if (pageFit) pageFit();                        // laid out as shown before an opened row is brought into sight
        // a scrolled section (rig--scroll) starts each page at its top, and stays where it was when
        // its page is drawn again (a row opened, a filter): review T148's second round
        root.scrollTop = same ? rtop : 0;
      }
      drawnPage = st.page;
      const sel = st.sel && body.querySelector(".rr--sel");
      if (sel) {                                       // the opened row in sight, without moving the page
        // its list, or the section where the section scrolls as a whole (rig--scroll)
        const sc = st.arr === "scroll" ? root : sel.closest(".rows__scroll");
        if (sc) {
          const z = drawnScale(), a = sel.getBoundingClientRect(), b = sc.getBoundingClientRect();
          if (a.bottom > b.bottom) sc.scrollTop += Math.min(a.bottom - b.bottom, a.top - b.top) / z;
          else if (a.top < b.top) sc.scrollTop -= (b.top - a.top) / z;
        }
      }
      const was = hot;
      hot = null;
      setHot(was);
    }

    /* Pointing at a row or at a number marks both, with no redraw. */
    function setHot(key) {
      if (key === hot) return;
      for (const n of body.querySelectorAll(".is-hot")) n.classList.remove("is-hot");
      hot = key;
      if (!key) return;
      for (const n of body.querySelectorAll(".rr, .dn")) if (n.dataset.key === key) n.classList.add("is-hot");
    }
    body.addEventListener("mouseover", (e) => {
      const n = e.target.closest(".rr, .dn");
      setHot(n ? n.dataset.key : null);
    });
    body.addEventListener("mouseleave", () => setHot(null));

    /* A click on a number or a row opens the row (its job in every mode), a second one closes it.
       On Find it opens the row's own page with the row open. */
    body.addEventListener("click", (e) => {
      if (actClick(e)) return;
      const n = e.target.closest(".rr, .dn");
      const r = n && rowById.get(n.dataset.key);
      if (!r || notTaken(e, drawnAt)) return;           // a double click, or a row that just slid under the pointer
      if (st.page === "find") change({ page: r.page.id, sel: r.id });
      else change({ sel: st.sel === r.id ? null : r.id });
    });

    draw(false);
    return {
      set: (patch) => {
        if (patch.mode && RIG_FILTERS.some((f) => f[0] === patch.mode) && patch.mode !== st.mode) change({ mode: patch.mode }, true);
      },
      hear: actHear,                   // a message's word on the actions list (rigHear, from vReference)
      // for the page's own tests: what was read, and what is shown (a copy; nothing here changes anything)
      summary: () => ({
        total: M.total, lost: M.lost, state: Object.assign({}, st),
        pages: M.pages.map((p) => ({ id: p.id, device: p.device, rows: p.rows.map((r) => r.id), axes: p.axes.map((r) => r.id),
                                     floor: p.floor, least: p.least,
                                     discs: p.rows.concat(p.axes).reduce((n, r) => n + r.discs.length, 0) })),
        actions: Object.assign(acts.model ? { total: Object.assign({}, acts.model.total), groups: acts.model.groups.length }
                                          : { loading: !!acts.loading, error: acts.error },
                               { wanted: acts.wanted, rev: acts.rev, heard: heard.block ? Object.assign({}, heard.block) : null,
                                 version: heard.version }),
      }),
    };
  }

  // ---------------------------------------------------------------- the picker (plan T277 stage P4b)

  /* The ore table, the place chooser and the desk panel's Picked (plan T277 §4.6). The ore table is one component in two homes: in
     Mining's place while `picks.showing` is null (no Back), else a layer over the view region
     (`#layer`), opened from Mining's "Ores" or the desk panel's Picked part, with Back. The place
     chooser is a second layer. Both are page state, not views: they send no hand pick, a message
     redraws the view under them and leaves them alone, and no change of view closes them. One table
     is on screen at a time: while a layer is open, the home in Mining's place draws nothing.
     The catalog (GET /api/catalog) is fetched the first time a home is on screen, never at page load,
     and again when a message's `picks.catalog_rev` differs from the held catalog's `rev`: at once
     while a home is on screen, else when one next opens. After a failure nothing is fetched until
     "Try again" (NP-R48). The draft (ticks and lowest qualities) is page state: it survives
     messages, a view changing under the layer and the table being left and opened again; "Back"
     drops it, and so does a message that carries the list sent (NP-R18, R49). No message rebuilds
     the rows: it redraws the top and the heads, and writes the cells again in place, so nothing
     moves under the pointer. Every text from the catalog or the payload is set as text; the page
     words only its own controls (the source words below, the counts, the buttons). */
  const PICK_SOURCE = { pick: "picked by hand", log: "from the log", body: "nearby, from the log", plan: "from the plan" };
  const PICK_NO_PLACE = "Place not known";
  const pk = {
    p: null,                 // the newest message's picks block, or null (an older service: no picker)
    cat: null,               // the catalog held: {rev, prices, ores, places}
    cstate: "none",          // the catalog: "none", "loading", "held" or "failed"
    cerr: "",                // a failure's reason: the service's `error`, or "no answer"
    cseq: 0,                 // the newest fetch (an older answer is dropped)
    asked: null,             // the message's revision the last fetch by catEnsure() was for: one fetch per revision
    layer: null,             // the layer open: null, "table" or "places"
    back: null,              // where the chooser's Back returns to: "table" (the layer) or "view"
    draft: null,             // [{id, q}] in ticked order, or null: no draft
    touched: false,          // the user changed the draft (a tick, a quality); untouched, it is the message's picks
    refused: null,           // the row a seventh tick was refused for, until the draft next changes
    sort: null,              // {key, dir}: a head chosen; null: the opening order
    here: false, mode: "all",   // the filters; with the sort, kept for the page load
    sys: null,               // the chooser's system
    open: null,              // the ore whose spot list is open in the table, or null: one at a time (T536)
    gen: 0,                  // a full redraw is due when a home's gen differs (a user's action, the catalog)
    scrollReset: false,      // the next full redraw starts the rows at the top (a sort or a filter)
    homes: { view: null, layer: null },
    rowsAt: 0,               // when a table's rows were last drawn (a click there just after is not taken)
    sent: null,              // the list a send carried, until a message carries it
    sending: false, sendTimer: 0,
    msgs: 0, sentMsg: 0,     // messages drawn so far; how many had been when the list was sent
    sentPlace: undefined,    // the spot a chooser's click sent, until a message carries it as the pick
    placesKey: "", placesGen: -1, placesAt: 0,
    clearing: false, panelKey: "",
    viewRoot: null,          // the home in Mining's place (kept across messages)
  };

  function picksOf(b) {
    const p = b && b.picks;
    return p && typeof p === "object" && !Array.isArray(p) ? p : null;
  }
  // [alone: kit]
  const pkStr = (x) => (typeof x === "string" && x ? x : null);
  // [alone: end]
  // [alone: ores]
  const pkObj = (x) => (x && typeof x === "object" && !Array.isArray(x) ? x : null);
  const pkCmp = (a, b) => (a < b ? -1 : a > b ? 1 : 0);
  // [alone: end]
  function pkPlace() {
    const pl = pk.p ? pkObj(pk.p.place) : null;
    return pl && pkStr(pl.spot) ? pl : null;
  }
  function pkSpot() { const pl = pkPlace(); return pl ? pl.spot : null; }
  function pkMax() { return pk.p && num(pk.p.max_ores) && pk.p.max_ores >= 1 ? Math.floor(pk.p.max_ores) : MAX_PICKS; }
  function pkSteps() { return pk.p && Array.isArray(pk.p.quality_steps) ? pk.p.quality_steps.filter((q) => Number.isInteger(q)) : []; }
  function pkQuality(x) {             // a lowest quality as worded in the payload ("600") or sent (600): a number, or null
    const n = typeof x === "number" ? x : typeof x === "string" && /^\d{1,4}$/.test(x) ? parseInt(x, 10) : NaN;
    return Number.isInteger(n) && n >= 1 && n <= 1000 ? n : null;
  }
  function pkStored() {               // the message's picks, as a draft's entries
    const xs = pk.p && Array.isArray(pk.p.ores) ? pk.p.ores : [];
    return xs.filter((x) => pkObj(x) && pkStr(x.ore)).map((x) => ({ id: x.ore, q: pkQuality(x.min_quality) }));
  }
  const pkSame = (a, b) => a.length === b.length && a.every((x, i) => x.id === b[i].id && x.q === b[i].q);
  function pkLastSeen() {
    const ls = pk.p && !pkObj(pk.p.place) ? pkObj(pk.p.last_seen) : null;
    return ls && pkStr(ls.spot) && pkStr(ls.text) ? ls : null;
  }

  // ---- the catalog
  function pkOnScreen() { return (pk.layer !== null && pk.layer !== "contracts" && pk.layer !== "goods" && pk.layer !== "blueprints" && pk.layer !== "shops" && pk.layer !== "guild") || !!(pk.viewRoot && pk.viewRoot.isConnected); }
  /* A catalog is fetched as a home first shows, and again when a message names a revision other than
     the one held, once per revision the message names (T533): an answer of another revision is held as
     it is. Before, every draw fetched again, and the answer's own draw is one, so a service that named a
     revision its fetch never returned was asked back to back for as long as a home stayed on screen. */
  function catEnsure() {
    if (!pk.p || pk.cstate === "loading" || pk.cstate === "failed") return;
    const rev = pkStr(pk.p.catalog_rev);
    if (pk.cstate === "held" && (!rev || rev === pk.cat.rev || rev === pk.asked)) return;
    pk.asked = rev;
    catLoad();
  }
  function catLoad() { catFetch(pk, "/api/catalog", catModel, "the answer was not an ore table", pkDraw); }
  /* One catalog's fetch, for any catalog's state `S` ({cat, cstate, cerr, cseq}: the ores' `pk`, the
     contracts' `ct`): loading, then held (`model(answer)` not null) or failed with the service's `error`;
     an older answer is dropped. `draw` redraws the homes of that catalog. */
  function catFetch(S, path, model, notWords, draw) {
    const n = ++S.cseq;
    S.cstate = "loading";
    S.cerr = "";
    draw();
    fetch(path, { cache: "no-store" })
      .then((r) => r.json().catch(() => null).then((a) => ({ r: r, a: a })))
      .then((x) => {
        if (n !== S.cseq) return;
        const cat = x.r.ok ? model(x.a) : null;
        if (cat) { S.cat = cat; S.cstate = "held"; return; }
        S.cstate = "failed";
        S.cerr = x.a && pkStr(x.a.error) ? x.a.error : x.r.ok ? notWords : "the service answered " + x.r.status;
      }, () => { if (n === S.cseq) { S.cstate = "failed"; S.cerr = "no answer"; } })
      .then(() => { if (n === S.cseq) guarded("picker", draw); });
  }
  function catModel(a) {
    if (!pkObj(a) || !Array.isArray(a.ores) || !Array.isArray(a.places)) return null;
    return { rev: pkStr(a.rev), prices: a.prices_from !== null && a.prices_from !== undefined,
             ores: a.ores.filter((r) => pkObj(r) && pkStr(r.ore)),
             places: a.places.filter((s) => pkObj(s) && pkStr(s.system) && Array.isArray(s.groups)) };
  }

  // [alone: table]
  /* <otab> The table component (NP-R47). Its
     builders name no column: they read a spec {columns, id(row), name(row), can(row), open(rows, ctx),
     marked(ctx)} whose columns each carry `key` (what a click on its head sorts by), `head` (its words),
     `dir` (its own direction: 1 ascending, -1 descending), `sort(row, ctx)` (the value sorted; null or
     undefined: none), `from` (where it stands on the first line: 0 always, or from a region of 1040 or
     1700 px, which its classes `hcls` and `ccls` carry), `cell(row, ctx)` (the cell: text, a node or a
     list), and when needed `extra(row)` (more classes for the cell), `when(rows)` (drawn at all),
     `can(ctx)` (its head can be chosen) and, for a second-line field, `line2: {label, drop, fcls, hcls}`
     (the field's label and its order of dropping: the lowest goes first; `field: false`: a head on the
     second line only, whose row draws no field there), and `head` null for a column with no first-line
     head or cell. A spec may add `choice(row, q, on)` (a ticked row's choice instead of the lowest
     quality: the contract table's tier; null for none, the goods table's), `lines(row, ctx)` (lines of the row's own right under its first
     line, before the second: the contract table's site lines; a row's extra lines go here),
     `under(row, ctx)` (a block of the row's own under its second line and above the lowest quality:
     the ore table's open spot list, T536), `rowCls(row, ctx)` (one more class for the row), `most` (the word of
     its limit in the refused row's line: "Four" for the blueprint table; none reads "Six") and
     `ticks: false` (no tick box and no head over it: a page that stands alone picks nothing). A cell whose class holds
     `clamp1` or `clamp2` has its whole text in its title. The tick, the refused
     seventh and the lowest-quality choice belong to the component: `st` is {sort, draft [{id, q}],
     refused, keep(row)}, and `on` hears {tick(id, name, e), quality(id, q), sort(column, e)}. A ticked
     row is never hidden by `keep`. Rows with no value in the sorted column stand after the rows with
     one, in both directions; ties by name, A to Z. */
  let otabSeq = 0;
  function otabCols(spec, rows) {
    return spec.columns.filter((c) => !c.when || c.when(rows));
  }
  const otabFirst = (cols) => cols.filter((c) => c.head);   // the columns of the first line
  function otabMarked(spec, st, ctx) {
    if (st.sort) return st.sort;
    const k = spec.marked(ctx);
    const c = spec.columns.find((x) => x.key === k);
    return c ? { key: k, dir: c.dir } : null;
  }
  function otabOrder(spec, rows, st, ctx) {
    const c = st.sort ? spec.columns.find((x) => x.key === st.sort.key) : null;
    if (!c) return spec.open(rows, ctx);
    const val = (r) => {
      const v = c.sort(r, ctx);
      return (typeof v === "number" && isFinite(v)) || (typeof v === "string" && v) ? v : null;
    };
    return rows.map((r) => [r, val(r)]).sort((a, b) => {
      if (a[1] === null || b[1] === null) {
        if (a[1] !== b[1]) return a[1] === null ? 1 : -1;
      } else {
        const d = typeof a[1] === "string" || typeof b[1] === "string" ? pkCmp(String(a[1]), String(b[1])) : a[1] - b[1];
        if (d) return d * st.sort.dir;
      }
      return pkCmp(spec.name(a[0]), spec.name(b[0]));
    }).map((x) => x[0]);
  }
  function otabHeads(spec, cols, st, ctx, on) {
    const marked = otabMarked(spec, st, ctx);
    const head = (c, words, cls) => {
      const b = h("button", "colh" + (cls ? " " + cls : ""), words);
      b.type = "button";
      if (marked && marked.key === c.key) {
        b.setAttribute("aria-sort", marked.dir > 0 ? "ascending" : "descending");
        b.appendChild(icon("down"));
      }
      if (c.can && !c.can(ctx)) b.disabled = true;
      else b.addEventListener("click", (e) => on.sort(c, e));
      return b;
    };
    const n = h("div", "otab__cols", spec.ticks === false ? null : h("span", ""), otabFirst(cols).map((c) => head(c, c.head, c.hcls)));
    const two = cols.filter((c) => c.line2).sort((a, b) => b.line2.drop - a.line2.drop);
    if (two.length) n.appendChild(h("div", "otab__cols2", two.map((c) => head(c, c.line2.label, "colh--quiet" + (c.line2.hcls ? " " + c.line2.hcls : "")))));
    return n;
  }
  function otabCell(c, r, ctx) {
    const v = c.cell(r, ctx);
    const n = h("span", c.ccls + (c.extra ? " " + c.extra(r) : ""), v === null || v === undefined ? null : v);
    if (/\bclamp[12]\b/.test(n.className)) n.title = n.textContent;
    return n;
  }
  function otabQuality(id, q, steps, on) {
    const name = "q-" + (++otabSeq);
    const opt = (v, words) => {
      const inp = h("input", "");
      inp.type = "radio";
      inp.name = name;
      inp.checked = v === q;
      inp.addEventListener("change", () => { if (inp.checked) on.quality(id, v); });
      return h("label", "seg__b", inp, words);
    };
    const seg = h("div", "seg", opt(null, "Any"), steps.map((s) => opt(s, String(s))));
    seg.setAttribute("role", "radiogroup");
    return h("div", "orow__q", h("span", "cap", "Lowest"), seg);
  }
  function otabRow(spec, cols, r, st, ctx, on) {
    const id = spec.id(r), can = spec.can(r);
    const at = st.draft ? st.draft.findIndex((d) => d.id === id) : -1;
    const refused = st.refused === id;
    const box = h("input", "");
    box.type = "checkbox";
    box.checked = at >= 0;
    box.disabled = !can;
    const tick = h("label", "tick" + (refused ? " tick--refused" : ""), box, icon("check"));
    // the label takes the click (the box is the page's state, never the browser's): a click from the
    // pointer or the keyboard is one change of the draft, or none when it is not taken
    tick.addEventListener("click", (e) => { e.preventDefault(); if (can) on.tick(id, spec.name(r), e); });
    const more = spec.rowCls ? spec.rowCls(r, ctx) : "";
    const row = h("div", "orow" + (at >= 0 ? " orow--picked" : "") + (can ? "" : " orow--nopick") + (refused ? " orow--refused" : "")
                  + (more ? " " + more : ""), spec.ticks === false ? null : tick, otabFirst(cols).map((c) => otabCell(c, r, ctx)));
    row.dataset.id = id;
    const own = spec.lines ? spec.lines(r, ctx) : null;
    if (own) row.appendChild(own);
    const fields = cols.filter((c) => c.line2 && c.line2.field !== false).sort((a, b) => b.line2.drop - a.line2.drop).map((c) => {
      const v = h("span", "", c.cell(r, ctx));
      if (!v.textContent) return null;
      v.title = v.textContent;
      return h("span", "orow__f" + (c.line2.fcls ? " " + c.line2.fcls : ""), h("b", "", c.line2.label), v);
    }).filter(Boolean);
    if (fields.length) row.appendChild(h("p", "orow__line2", fields));
    const under = spec.under ? spec.under(r, ctx) : null;
    if (under) row.appendChild(under);
    const choice = at < 0 ? null : spec.choice ? spec.choice(r, st.draft[at].q, on) : otabQuality(id, st.draft[at].q, ctx.steps || [], on);
    if (choice) row.appendChild(choice);
    if (refused) row.appendChild(h("p", "orow__refuse", icon("warn"), (spec.most || "Six") + " at most: untick one to pick " + spec.name(r) + "."));
    return row;
  }
  /* The heads and the rows of one table: {cols (the drawn columns), heads, rows (the scroll box), items
     [{el, r}]}. */
  function otabTable(spec, rows, st, ctx, on) {
    const cols = otabCols(spec, rows);
    const ticked = new Set((st.draft || []).map((d) => d.id));
    const shown = otabOrder(spec, rows, st, ctx).filter((r) => ticked.has(spec.id(r)) || !st.keep || st.keep(r));
    const box = h("div", "otab__rows");
    const items = shown.map((r) => { const el = otabRow(spec, cols, r, st, ctx, on); box.appendChild(el); return { el: el, r: r }; });
    return { cols: cols, heads: otabHeads(spec, cols, st, ctx, on), rows: box, items: items };
  }
  /* A message: each drawn row's first-line cells written again in place (the place's share may have
     changed); no row is added, taken away or moved. */
  function otabRefresh(spec, tb, ctx) {
    for (const it of tb.items) {
      otabFirst(tb.cols).forEach((c, i) => {
        const old = it.el.children[i + (spec.ticks === false ? 0 : 1)];
        const now = otabCell(c, it.r, ctx);
        if (old && (old.textContent !== now.textContent || old.className !== now.className)) old.replaceWith(now);
      });
    }
  }
  /* </otab> */
  // [alone: end]

  // [alone: ores]
  // ---- the ore table: its columns (the only code that reads a catalog row's cells) and its rules
  const pkNum = (s) => {              // a worded figure as a number: "3,570" -> 3570
    if (typeof s !== "string") return null;
    const n = parseFloat(s.replace(/,/g, ""));
    return isFinite(n) ? n : null;
  };
  function oreHere(r, ctx) {          // the row's entry for the effective place, or null
    const at = pkObj(r.at);
    return ctx.spot && at && Object.prototype.hasOwnProperty.call(at, ctx.spot) ? pkObj(at[ctx.spot]) : null;
  }
  const oreTop = (r) => (pkStr(r.top) ? [r.top, pkStr(r.top_rocks) ? [" ", h("i", "", r.top_rocks)] : null] : null);
  const orePrice = (r) => {
    const s = pkObj(r.sell);
    return s && pkStr(s.price) ? [h("b", "", s.price), pkStr(s.date) ? [" ", h("span", "fdate", "(" + s.date + ")")] : null,
                                  pkStr(s.at) ? " " + s.at : null] : null;
  };
  const oreRefine = (r) => {
    const f = pkObj(r.refine);
    return f && pkStr(f.bonus) ? f.bonus + (pkStr(f.date) ? " (" + f.date + ")" : "") + (pkStr(f.at) ? " " + f.at : "") : null;
  };
  const oreCrafts = (r) => { const c = pkObj(r.crafts); return c && pkStr(c.cell) ? c.cell : null; };
  const oreValue = (x) => (pkObj(x) && num(x.value) ? x.value : null);
  const ORE_MODES = { Ship: 0, ROC: 1, Hand: 2 };
  const anyCrafts = (rows) => rows.some((r) => pkObj(r.crafts));
  const ORE_COLUMNS = [
    { key: "ore", head: "Ore", dir: 1, from: 0, hcls: "", ccls: "orow__ore clamp1", sort: (r) => r.ore,
      cell: (r, ctx) => (oreSpots(r, ctx) ? [r.ore, icon("down", "ochev")] : r.ore) },
    { key: "mode", head: "Mode", dir: 1, from: 1700, hcls: "colhw", ccls: "orow__wide clamp1",
      sort: (r) => (Object.prototype.hasOwnProperty.call(ORE_MODES, r.mode) ? ORE_MODES[r.mode] : null), cell: (r) => pkStr(r.mode) },
    { key: "tier", head: "Tier", dir: -1, from: 0, hcls: "", ccls: "orow__tier clamp1",
      extra: (r) => (pkStr(r.tier) ? "" : "orow__tier--mode orow__tierw"),
      sort: (r) => (pkStr(r.tier) && num(r.tier_rank) ? r.tier_rank : null), cell: (r) => pkStr(r.tier) || pkStr(r.mode) },
    { key: "rock", head: "One rock", dir: 1, from: 1700, hcls: "colhw colh--num", ccls: "orow__wide num",
      sort: (r) => pkNum(r.rock), cell: (r) => pkStr(r.rock), line2: { label: "One rock", drop: 1, fcls: "orow__f--one" } },
    { key: "top", head: "Likeliest", dir: 1, from: 0, hcls: "colh--num", ccls: "orow__clu num", sort: (r) => pkNum(r.top), cell: oreTop },
    { key: "here", head: "Here", dir: -1, from: 0, hcls: "colh--num", ccls: "orow__here num", can: (ctx) => !!ctx.spot,
      sort: (r, ctx) => { const x = oreHere(r, ctx); return x && num(x.share) ? x.share : null; },
      cell: (r, ctx) => { const x = oreHere(r, ctx); return x ? pkStr(x.text) : null; } },
    { key: "price", head: "Best price", dir: -1, from: 0, hcls: "", ccls: "orow__price clamp1", sort: (r) => oreValue(r.sell), cell: orePrice },
    { key: "crafts", head: "Crafts", dir: -1, from: 1040, hcls: "colh1", ccls: "orow__crafts1 clamp1", when: anyCrafts,
      sort: (r) => oreValue(r.crafts), cell: oreCrafts, line2: { label: "Crafts", drop: 4, fcls: "orow__f--crafts", hcls: "colh2-crafts" } },
    { key: "found", head: "Found", dir: 1, from: 1700, hcls: "colhw", ccls: "orow__wide clamp1",
      sort: (r) => (num(r.spots) ? r.spots : null), cell: (r) => pkStr(r.found_text), line2: { label: "Found", drop: 2, fcls: "orow__f--found" } },
    { key: "refine", head: "Best refinery", dir: -1, from: 1700, hcls: "colhw", ccls: "orow__wide clamp1",
      sort: (r) => oreValue(r.refine), cell: oreRefine, line2: { label: "Refinery", drop: 3, fcls: "orow__f--ref" } },
    { key: "crafts", head: "Crafts", dir: -1, from: 1700, hcls: "colhw", ccls: "orow__wide clamp1", when: anyCrafts,
      sort: (r) => oreValue(r.crafts), cell: oreCrafts },
  ];
  /* The opening order (plan §4.6): with a place, the ores with an entry there first, the ship ores,
     then the ROC and hand ores, each by share, the largest first; then every other ore, the rarest
     tier first (an ore with no tier after those with one); the rows that cannot be picked last; ties
     by name. Without a place, the same without the first run. */
  function oreOpen(rows, ctx) {
    const run = (r) => {
      if (r.pickable !== true) return [3, 0];
      const x = oreHere(r, ctx);
      if (x) return [r.mode === "Ship" ? 0 : 1, -(num(x.share) ? x.share : 0)];
      return [2, -(pkStr(r.tier) && num(r.tier_rank) ? r.tier_rank : -1)];
    };
    return rows.map((r) => [r, run(r)]).sort((a, b) => a[1][0] - b[1][0] || a[1][1] - b[1][1] || pkCmp(a[0].ore, b[0].ore))
      .map((x) => x[0]);
  }
  /* The spot list a row opens (T536; STATE.md "Best spots"): a stored pick's own (`picks.ores[i]`, at
     its lowest quality), else the row's for the place's system, else the row's with no place (`""`);
     null when there is none to draw (no chevron then, and the name opens nothing). One row is open at
     a time (`pk.open`, page state like the draft): a click on its name opens it, a second closes it. */
  function oreSpots(r, ctx) {
    if (ctx.picked && ctx.picked.has(r.ore)) {
      const own = bsOf(ctx.picked.get(r.ore));
      if (own) return own;
    }
    const all = pkObj(r.best_spots);
    if (!all) return null;
    const key = ctx.system && Object.prototype.hasOwnProperty.call(all, ctx.system) ? ctx.system : "";
    return Object.prototype.hasOwnProperty.call(all, key) ? bsOf(all[key]) : null;
  }
  // [alone: end]
  function orePicked(xs, key) {        // the stored picks' own best spots by ore (`picks.ores[i].best_spots`), or another key's
    const m = new Map(), k = key || "best_spots";
    for (const x of Array.isArray(xs) ? xs : []) if (pkObj(x) && pkStr(x.ore) && k in x) m.set(x.ore, x[k]);
    return m;
  }
  /* The MODULES line under an open row's spot list (T552, the open row): a
     picked ore's own block (`picks.ores[i].modules`), else the row's; the label in the list head's
     type, the line form with its rungs. None when neither sends the key (a model from before T544). */
  function oreMods(r, ctx) {
    const have = [];
    if (ctx.mods && ctx.mods.has(r.ore)) have.push(ctx.mods.get(r.ore));
    if (pkObj(r) && "modules" in r) have.push(r.modules);
    if (!have.length) return null;
    const m = have.find((x) => pkObj(x)) || have[0];
    return h("div", "omod omod--row", h("span", "cap omod__k", "Modules"), modValue(modWords(m), "line"));
  }
  const orePickedMods = (xs) => orePicked(xs, "modules");   // the stored picks' own modules by ore
  // [alone: ores]
  function oreUnder(r, ctx) {          // an open row's spot list, then its MODULES line
    return add(document.createDocumentFragment(), [spotList(oreSpots(r, ctx)), oreMods(r, ctx)]);
  }
  const oreIsOpen = (r, ctx) => ctx.open === r.ore && !!oreSpots(r, ctx);
  const ORE_TABLE = { columns: ORE_COLUMNS, id: (r) => r.ore, name: (r) => r.ore, can: (r) => r.pickable === true,
                      open: oreOpen, marked: (ctx) => (ctx.spot ? "here" : "tier"),
                      here: (r, ctx) => !!oreHere(r, ctx), mode: (r) => r.mode,
                      under: (r, ctx) => (oreIsOpen(r, ctx) ? oreUnder(r, ctx) : null),
                      rowCls: (r, ctx) => (oreIsOpen(r, ctx) ? "orow--open" : "") };
  // [alone: end]
  function oreToggle(e) {              // a click on an ore's name: its list opens, or closes; one open at a time
    const cell = e.target && e.target.closest ? e.target.closest(".orow__ore") : null;
    const row = cell ? cell.closest(".orow") : null;
    if (!row || !cell.querySelector(".ochev") || notTaken(e, pk.rowsAt)) return;
    pk.open = pk.open === row.dataset.id ? null : row.dataset.id;
    pkDraw();
  }

  // ---- a home of the table: the top (title, place, suggestion, filters, count, send, Back), the heads, the rows
  function pkCtx() {
    const pl = pkPlace();
    return { spot: pkSpot(), steps: pkSteps(), system: pl && pkStr(pl.system), picked: orePicked(pk.p && pk.p.ores),
             mods: orePickedMods(pk.p && pk.p.ores), open: pk.open };
  }
  function pkButton(cls, ic, words, onClick) {
    const b = h("button", "pbtn" + (cls ? " " + cls : ""), ic ? icon(ic) : null, words);
    b.type = "button";
    b.addEventListener("click", onClick);
    return b;
  }
  function pkPlaceLine(pick) {        // the place and where it comes from (`pick`: a pick's own text after a dot)
    const pl = pkPlace();
    if (!pl) return h("p", "otab__place", h("span", "otab__src", PICK_NO_PLACE));
    const src = pl.from === "pick" && pick ? (pkStr(pl.text) ? "· " + pl.text : "") : PICK_SOURCE[pl.from] || "";
    const w = pkPlaceWords(pl);
    return h("p", "otab__place", t("b", "", w.name, 1), w.sub ? h("span", "otab__src", w.sub) : null, src ? h("span", "otab__src", src) : null);
  }
  function pkClearPlace() {
    const pl = pkPlace();
    return pl && pl.from === "pick"
      ? pkButton("pbtn--sm pbtn--quiet", "x", "Clear", (e) => change("/api/picks/place", { spot: null }, e.currentTarget, "The place", null, e))
      : null;
  }
  function pkSuggest() {              // "Last seen: Lyria, Nov 30, 7:56 AM" and Use, while no place is known
    const ls = pkLastSeen();
    if (!ls) return null;
    const use = pkButton("pbtn--sm", null, "Use", (e) => pkPickPlace(ls.spot, e.currentTarget, e));
    return h("div", "suggest", icon("pin"), t("p", "", ls.text, 1), use);
  }
  function pkSendWords(n) {
    const ores = n === 1 ? "1 ore" : n + " ores";
    return pk.sending ? "Showing " + ores + "…" : n ? "Show " + ores : "Show ores";
  }
  function pkTopKey(layer) {
    const pl = pkPlace();
    return JSON.stringify([layer, pk.cstate, pl && [pl.spot, pl.name, pl.from, pl.text, pkTownKey(pl)], pkLastSeen(), pkMax(),
                           pk.draft ? pk.draft.length : 0, !!pk.refused, pk.sending, pk.here, pk.mode, pkStored().length === 0]);
  }
  function pkTop(which) {
    const layer = which === "layer";
    const held = pk.cstate === "held";
    const title = h("div", "otab__title", h("h1", "act__kind", icon("find"), "Ores"));
    const top = h("div", "otab__top", title);
    const back = layer ? pkButton("pbtn--quiet" + (held ? "" : " pbtn--sm"), "x", "Back", (e) => { if (e.detail < 2) pkBackTable(); }) : null;
    if (!held) {                       // loading or failed: the frame and one line, nothing that acts on rows
      if (back) title.appendChild(back);
      return top;
    }
    title.append(pkPlaceLine(false),
                 pkButton("pbtn--sm pbtn--quiet", "pin", "Pick a place", (e) => { if (e.detail < 2) pkOpenPlaces(layer ? "table" : "view"); }));
    const clear = pkClearPlace();
    if (clear) title.appendChild(clear);
    const sg = pkSuggest();
    if (sg) top.appendChild(sg);
    const spot = pkSpot();
    const seg = (name, opts) => {
      const s = h("div", "seg");
      s.setAttribute("role", "radiogroup");
      for (const o of opts) {
        const inp = h("input", "");
        inp.type = "radio";
        inp.name = name + "-" + which;
        inp.checked = o.on;
        inp.disabled = !!o.off;
        inp.addEventListener("change", () => { if (inp.checked) pkFilter(name, o.v); });
        s.appendChild(h("label", "seg__b", inp, o.words));
      }
      return s;
    };
    const here = pk.here && !!spot;
    const n = pk.draft ? pk.draft.length : 0;
    const send = pkButton("otab__send", "check", pkSendWords(n), (e) => pkSend(e.currentTarget, e));
    send.disabled = n === 0 || pk.sending;
    top.appendChild(h("div", "otab__bar",
      seg("f-here", [{ v: true, words: "Here", on: here, off: !spot }, { v: false, words: "All", on: !here }]),
      seg("f-mode", [["Ship", "Ship"], ["ROC", "ROC"], ["Hand", "Hand"], ["all", "All"]].map((x) => ({ v: x[0], words: x[1], on: pk.mode === x[0] }))),
      h("p", "otab__count" + (pk.refused ? " otab__count--full" : ""), h("b", "num", String(n)), " of " + pkMax() + " picked"),
      send, back));
    if (!pkStored().length && !n) {
      top.appendChild(h("p", "otab__first", "Tick up to six ores to see them as cards on Mining, each with a lowest quality if you want one."));
    }
    return top;
  }
  function pkStateNode() { return otabState(pk, "ore table", catLoad); }
  function otabState(S, noun, load) { // loading, or the reason it failed and one way to try again
    if (S.cstate === "failed") {
      const again = pkButton("", null, "Try again", (e) => { if (e.detail < 2) load(); });
      return h("div", "otab__state vfail frame", h("p", "vfail__t", "The " + noun + " could not be loaded"), t("p", "vfail__sub", S.cerr, 3), again);
    }
    return h("div", "otab__state", h("p", "v__wait", "Loading the " + noun + "…"));
  }
  const pkOn = {
    tick(id, name, e) {
      if (notTaken(e, pk.rowsAt) || !pk.draft) return;
      const i = pk.draft.findIndex((d) => d.id === id);
      if (i >= 0) { pk.draft.splice(i, 1); pk.refused = null; }
      else if (pk.draft.length >= pkMax()) pk.refused = id;     // refused in place; the draft keeps its six
      else { pk.draft.push({ id: id, q: null }); pk.refused = null; }
      pk.touched = true;
      pkDraw();
    },
    quality(id, q) {
      const d = pk.draft && pk.draft.find((x) => x.id === id);
      if (!d) return;
      d.q = q;
      pk.touched = true;
      const was = pk.refused;
      pk.refused = null;
      if (was) pkDraw();
    },
    sort(c, e) {
      if (notTaken(e, pk.rowsAt)) return;
      pk.sort = pk.sort && pk.sort.key === c.key ? { key: c.key, dir: -pk.sort.dir } : { key: c.key, dir: c.dir };
      pk.scrollReset = true;
      pkDraw();
    },
  };
  function pkFilter(name, v) {
    if (name === "f-here") pk.here = v; else pk.mode = v;
    pk.scrollReset = true;
    pkDraw();
  }
  function homeDraw(root, which) {
    const old = pk.homes[which];
    const keep = old && old.root === root && old.tb && !pk.scrollReset ? old.tb.rows.scrollTop : 0;
    root.textContent = "";
    const hm = { root: root, gen: pk.gen, spot: pkSpot(), top: pkTop(which), topKey: pkTopKey(which), tb: null };
    pk.homes[which] = hm;
    root.appendChild(hm.top);
    if (pk.cstate !== "held") { root.appendChild(pkStateNode()); return; }
    const ctx = pkCtx();
    const st = { sort: pk.sort, draft: pk.draft || [], refused: pk.refused,
                 keep: (r) => (!pk.here || !ctx.spot || ORE_TABLE.here(r, ctx)) && (pk.mode === "all" || ORE_TABLE.mode(r) === pk.mode) };
    hm.tb = otabTable(ORE_TABLE, pk.cat.ores, st, ctx, pkOn);
    hm.tb.rows.addEventListener("click", oreToggle);
    root.appendChild(hm.tb.heads);
    if (!pk.cat.prices) root.appendChild(h("p", "otab__why", "Best price: no price table on this PC yet."));
    root.appendChild(hm.tb.rows);
    hm.tb.rows.scrollTop = keep;
    pk.rowsAt = Date.now();
  }
  function homeSync(root, which) {
    const hm = pk.homes[which];
    if (!hm || hm.root !== root || hm.gen !== pk.gen || !root.firstChild) { homeDraw(root, which); return; }
    const key = pkTopKey(which);
    if (key !== hm.topKey) {
      const top = pkTop(which);
      hm.top.replaceWith(top);
      hm.top = top;
      hm.topKey = key;
    }
    const spot = pkSpot();
    // another place with a spot list open: the list is the place's system's, so the rows are drawn afresh
    if (hm.tb && spot !== hm.spot && pk.open) { homeDraw(root, which); return; }
    if (hm.tb && spot !== hm.spot) {   // another place: the Here cells and the heads, the rows where they are
      hm.spot = spot;
      const ctx = pkCtx();
      otabRefresh(ORE_TABLE, hm.tb, ctx);
      const heads = otabHeads(ORE_TABLE, hm.tb.cols, { sort: pk.sort }, ctx, pkOn);
      hm.tb.heads.replaceWith(heads);
      hm.tb.heads = heads;
    }
  }

  // ---- the place chooser (S3): the systems, the groups in the catalog's order, a click picks at once
  function placesKey() {
    const pl = pkPlace();
    return JSON.stringify([pk.cstate, pk.cat && pk.cat.rev, pl && [pl.spot, pl.name, pl.from, pl.text, pkTownKey(pl)], pkLastSeen(), pk.sys,
                           pk.gspot, pk.greg]);
  }
  const pkTownKey = (pl) => (pl && pkObj(pl.town) && pkStr(pl.town.key)) || null;        // a town picked with its planet (T1081)
  function pkPlaceWords(pl) {          // a place's name, and for a town picked on a planet: "Burchard's Main Site", then "Liar's Ford, Nyx I"
    const name = pkStr(pl.name) || pl.spot, town = pkTownKey(pl) ? pl.town : null;
    return { name: town ? pkTownName(town) : name, sub: town ? (pkStr(town.map) ? town.name + ", " : "") + name : null };
  }
  const pkTownName = (x) => (pkStr(x.map) ? x.map + (x.guess === true ? "?" : "") : pkStr(x.name) || "");
  const groundOf = (s) => (pkObj(s) && pkObj(s.ground) && Array.isArray(s.ground.regions) && s.ground.regions.length ? s.ground : null);
  /* A place's second level (T1081): a planet whose ores are listed by their ground (Nyx I) opens on its towns instead of
     being picked: a region's towns by the name the star map shows, each with its own name small and the ores on its land;
     the whole planet first; and one search field over the towns and every named site, both names of each. A town with no
     name on the map stands last, dim, by its own name. A click picks: the planet, or the town with it (a site: its town). */
  const GROUND_FOUND = 24;             // results drawn of a search; the rest are counted
  function groundDraw(root, s, pl) {
    const g = s.ground;
    const regions = g.regions.filter((r) => pkObj(r) && pkStr(r.name) && Array.isArray(r.towns));
    const key = pl && pl.from === "pick" && pl.spot === s.spot ? pkTownKey(pl) : null;
    if (!regions.some((r) => r.name === pk.greg)) {
      const mine = key && regions.find((r) => r.towns.some((x) => x.town === key));
      pk.greg = (mine || regions[0]).name;
    }
    const inp = h("input", "find__in");
    inp.type = "search";
    inp.autocomplete = "off";
    inp.spellcheck = false;
    inp.maxLength = 60;
    inp.value = pk.gq || "";
    inp.placeholder = "A town or a site";
    const seg = h("div", "seg seg--wrap");
    seg.setAttribute("role", "radiogroup");
    for (const r of regions) {
      const b = h("input", "");
      b.type = "radio";
      b.name = "region";
      b.dataset.region = r.name;
      b.checked = r.name === pk.greg && !(pk.gq || "").trim();
      b.addEventListener("change", () => { if (b.checked) { pk.greg = r.name; pk.gq = ""; placesDraw(root); } });
      seg.appendChild(h("label", "seg__b", b, r.name, h("span", "seg__n", String(r.towns.length))));
    }
    const whole = h("button", "spot spot--whole", h("span", "spot__n", h("b", "", "All of " + s.name), " · the whole planet"),
                    h("span", "spot__o", pkStr(s.ores) || ""));
    whole.type = "button";
    whole.setAttribute("aria-pressed", String(!!pl && pl.from === "pick" && pl.spot === s.spot && !key));
    whole.addEventListener("click", (e) => pkPickPlace(s.spot, whole, e));
    root.appendChild(h("div", "places__bar", h("label", "find__box", icon("find"), inp), whole));
    root.appendChild(h("div", "places__bar", seg));
    const list = h("div", "gtowns");
    const townBtn = (x, region, site) => {        // `site`: a site searched for, whose town the click picks
      const named = !!(site || pkStr(x.map));
      const b = h("button", "spot spot--town" + (named ? "" : " spot--unnamed"),
                  h("span", "spot__n", h("b", "", site || pkTownName(x))),
                  h("span", "spot__t", named ? x.name : "no name on the map", region ? ", " + region : ""),
                  h("span", "spot__o", pkStr(x.ores) || ""));
      b.type = "button";
      b.title = (site || pkTownName(x)) + (named ? ", " + x.name : "");
      b.setAttribute("aria-pressed", String(!site && key === x.town));
      b.addEventListener("click", (e) => pkPickPlace(s.spot, b, e, x.town));
      return b;
    };
    const fill = () => {
      const q = inp.value.trim().toLowerCase();
      list.textContent = "";
      if (!q) {
        for (const x of (regions.find((r) => r.name === pk.greg) || regions[0]).towns) list.appendChild(townBtn(x, null, null));
        return;
      }
      const by = new Map(), found = [];
      for (const r of regions) for (const x of r.towns) {
        by.set(x.town, [x, r.name]);
        if ((x.name + "\n" + (pkStr(x.map) || "")).toLowerCase().includes(q)) found.push([x, r.name, null]);
      }
      for (const v of Array.isArray(g.sites) ? g.sites : []) {
        const at = Array.isArray(v) && pkStr(v[0]) ? by.get(v[1]) : null;
        if (at && v[0] !== at[0].map && v[0].toLowerCase().includes(q)) found.push([at[0], at[1], v[0]]);
      }
      if (!found.length) list.appendChild(h("p", "otab__first", "No town or site on " + s.name + " has that in its name."));
      else if (found.length > GROUND_FOUND) {          // above the results: under them it stood below the list's edge
        list.appendChild(h("p", "otab__first", "+" + (found.length - GROUND_FOUND) + " more: type more of the name"));
      }
      found.slice(0, GROUND_FOUND).forEach((f) => list.appendChild(townBtn(f[0], f[1], f[2])));
    };
    inp.addEventListener("input", () => {
      pk.gq = inp.value;
      for (const r of seg.querySelectorAll("input")) r.checked = r.dataset.region === pk.greg && !pk.gq.trim();
      fill();
    });
    inp.addEventListener("keydown", (e) => { if (e.key === "Escape" && inp.value) { e.stopPropagation(); inp.value = pk.gq = ""; inp.dispatchEvent(new Event("input")); } });
    fill();
    root.appendChild(h("div", "pgroups", h("div", "pgroups__in pgroups__in--ground", list)));
    root.appendChild(h("p", "places__foot", "Large: the name the star map shows. \"?\": the town has no guild hall, so its largest site is named, a guess. Small: the town."));
    pk.placesAt = Date.now();
    pk.placesKey = placesKey();        // the region is settled here: a message that changes nothing redraws nothing
    return inp;
  }
  function placesDraw(root) {
    const typing = document.activeElement && root.contains(document.activeElement) && document.activeElement.classList.contains("find__in")
      ? document.activeElement.selectionStart : null;    // a redraw under the search field keeps the cursor in it
    root.textContent = "";
    pk.placesKey = placesKey();
    pk.placesGen = pk.gen;
    const pl = pkPlace();
    const title = h("div", "otab__title", h("h1", "act__kind", icon("pin"), "Pick a place"));
    if (pk.cstate === "held") {
      title.appendChild(pkPlaceLine(true));
      const clear = pkClearPlace();
      if (clear) title.appendChild(clear);
    }
    const level = pk.cstate === "held" && pk.gspot ? pk.cat.places.flatMap((s) => s.groups.flatMap((g) => (pkObj(g) && Array.isArray(g.spots) ? g.spots : [])))
      .find((s) => pkObj(s) && s.spot === pk.gspot && groundOf(s)) : null;
    title.appendChild(pkButton("pbtn--sm pbtn--quiet", "x", "Back", (e) => {
      if (e.detail > 1) return;
      if (!level) { pkBackPlaces(); return; }
      pk.gspot = null;                 // Back from a planet's towns: the systems and their places
      pk.gq = "";
      placesDraw(root);
    }));
    root.appendChild(title);
    if (pk.cstate !== "held") { root.appendChild(pkStateNode()); return; }
    if (level) {
      const inp = groundDraw(root, level, pl);
      if (typing !== null) { inp.focus(); inp.setSelectionRange(typing, typing); }
      return;
    }
    const systems = pk.cat.places;
    if (!systems.some((s) => s.system === pk.sys)) {
      const mine = pl && pkStr(pl.system) && systems.find((s) => s.system === pl.system);
      pk.sys = mine ? mine.system : systems.length ? systems[0].system : null;
    }
    const spotsOf = (g) => (pkObj(g) && Array.isArray(g.spots) ? g.spots.filter((s) => pkObj(s) && pkStr(s.spot)) : []);
    const seg = h("div", "seg");
    seg.setAttribute("role", "radiogroup");
    for (const s of systems) {
      const inp = h("input", "");
      inp.type = "radio";
      inp.name = "sys";
      inp.checked = s.system === pk.sys;
      inp.addEventListener("change", () => { if (inp.checked) { pk.sys = s.system; placesDraw(root); } });
      const count = s.groups.reduce((n, g) => n + spotsOf(g).length, 0);
      seg.appendChild(h("label", "seg__b", inp, s.system, h("span", "seg__n", String(count))));
    }
    root.appendChild(h("div", "places__bar", seg, pkSuggest() || h("p", "otab__first", "A click picks the place at once.")));
    const inner = h("div", "pgroups__in");
    const sys = systems.find((s) => s.system === pk.sys);
    for (const g of sys ? sys.groups : []) {      // the catalog's order: no group or place is sorted here
      const spots = spotsOf(g);
      if (!spots.length) continue;
      inner.appendChild(h("div", "pgroup", t("h3", "pgroup__h cap", pkStr(g.body) || "Belts and bases", 1), spots.map((s) => {
        const picked = !!pl && pl.from === "pick" && pl.spot === s.spot;
        const b = h("button", "spot" + (pl && pl.from === "log" && pl.spot === s.spot ? " spot--log" : ""),
                    h("span", "spot__n", h("b", "", pkStr(s.name) || s.spot), pkStr(s.kind) ? " · " + s.kind : null),
                    h("span", "spot__o", pkStr(s.ores) || ""), groundOf(s) ? h("span", "spot__in", "Its towns ›") : null);
        b.type = "button";
        b.title = pkStr(s.name) || s.spot;
        b.setAttribute("aria-pressed", String(picked));
        b.addEventListener("click", (e) => {
          if (!groundOf(s)) { pkPickPlace(s.spot, b, e); return; }
          if (notTaken(e, pk.placesAt) || e.detail > 1) return;
          pk.gspot = s.spot;           // T1081: its towns, one level down
          pk.greg = null;
          pk.gq = "";
          placesDraw(root);
        });
        return b;
      })));
    }
    root.appendChild(h("div", "pgroups", inner));
    pk.placesAt = Date.now();
  }
  async function pkPickPlace(spot, btn, e, town) {
    if (notTaken(e, pk.placesAt) || btn.getAttribute("aria-pressed") === "true") return;
    if (busy || (e && e.detail > 1)) return;
    let took = false;
    pk.sentPlace = spot;
    pk.sentTown = town || null;
    await change("/api/picks/place", town ? { spot: spot, town: town } : { spot: spot }, btn, "The place", () => { took = true; }, e);
    if (!took && pk.sentPlace === spot) pk.sentPlace = undefined;
    else if (took) pkPlaceArrived();   // the message may have come before the answer
  }
  function pkPlaceArrived() {
    const pl = pkPlace();
    if (pk.sentPlace !== undefined && pl && pl.from === "pick" && pl.spot === pk.sentPlace && pkTownKey(pl) === pk.sentTown) {
      pk.sentPlace = undefined;
      if (pk.layer === "places") pkBackPlaces();
    }
  }

  // ---- opening and closing
  function pkOpenTable() {
    if (!pk.p) return;
    if (!pk.draft) { pk.draft = pkStored(); pk.touched = false; }
    pk.layer = "table";
    pkDraw();
  }
  function pkOpenPlaces(back) {
    if (!pk.p) return;
    pk.back = back;
    pk.gspot = pk.greg = null;         // T1081: on the first level, no planet's towns, nothing searched for
    pk.gq = "";
    pk.sys = null;                     // opens on the place's system (else the catalog's first), not the last one chosen
    pk.layer = "places";
    pkDraw();
  }
  function pkBackTable() {             // Back: the draft is dropped; the filters and the sort stay
    pk.draft = null;
    pk.touched = false;
    pk.refused = null;
    pk.layer = null;
    pkDraw();
  }
  function pkBackPlaces() {
    pk.layer = pk.back === "table" ? "table" : null;
    pkDraw();
  }
  function pkSentArrived() {           // a message carries the list sent: the draft is done
    pk.sent = null;
    pk.sending = false;
    clearTimeout(pk.sendTimer);
    pk.draft = null;
    pk.touched = false;
    pk.refused = null;
    if (pk.layer === "table") pk.layer = null;
    pk.gen++;
  }
  async function pkSend(btn, e) {
    if (!pk.draft || !pk.draft.length || pk.sending || busy || (e && e.detail > 1)) return;
    const list = pk.draft.map((d) => ({ id: d.id, q: d.q }));
    pk.sent = list;
    pk.sentMsg = pk.msgs;
    pk.sending = true;
    btn.lastChild.textContent = pkSendWords(list.length);
    let took = false;
    await change("/api/picks/ores", { ores: list.map((d) => ({ ore: d.id, min_quality: d.q })) }, btn, "The pick list", () => { took = true; }, e);
    if (!took) {                       // refused, or no answer: the draft stays as it was
      pk.sent = null;
      pk.sending = false;
      // the words were set by hand above, so the top's key (drawn before the send) still matches: set them back
      btn.lastChild.textContent = pkSendWords(pk.draft ? pk.draft.length : 0);
    } else if (pkSentShown()) {
      pkSentArrived();                 // the message came before the answer
    } else {
      clearTimeout(pk.sendTimer);
      pk.sendTimer = setTimeout(() => { pk.sending = false; guarded("picker", pkRefresh); }, CHANGE_HOLD_MS);
    }
    guarded("picker", pkRefresh);
  }
  function pkFromPanel(e) {            // "Ore table" and "Pick ores": one table on screen at a time
    if (e && e.detail > 1) return;
    closePanel();
    if (pk.viewRoot && pk.viewRoot.isConnected && !pk.layer) return;
    pkOpenTable();
  }
  async function pkClear(btn, e) {
    if (busy || (e && e.detail > 1)) return;
    const pl = pkPlace();
    const steps = [{ path: "/api/picks/ores", body: { ores: [] }, what: "The pick list" }];
    if (pl && pl.from === "pick") steps.push({ path: "/api/picks/place", body: { spot: null }, what: "The place" });
    pk.clearing = true;
    renderPicked();
    await changeSteps(steps, btn, e, () => { pk.clearing = false; renderPicked(); });
  }

  // ---- drawing
  function pkDraw() {                  // a user's action or the catalog: every home on screen afresh
    pk.gen++;
    pkRefresh();
  }
  function pkLayerRoot() {
    const L = ui.layer;
    const kind = pk.p || pk.layer === "guild" ? pk.layer : null;
    if ((L.dataset.kind || "") !== (kind || "")) {
      L.textContent = "";
      L.dataset.kind = kind || "";
      pk.homes.layer = null;
      pk.placesKey = "";
      if (kind) L.appendChild(h("div", kind === "table" ? "otab" : kind === "contracts" ? "otab otab--fam" : kind === "goods" ? "otab otab--goods"
                                     : kind === "blueprints" ? "otab otab--bp" : kind === "shops" ? "otab otab--shops" : kind === "guild" ? "v gjall" : "places"));
      L.setAttribute("aria-label", kind === "places" ? "Pick a place" : kind === "contracts" ? "Contracts" : kind === "goods" ? "Goods"
                                   : kind === "blueprints" ? "Blueprints" : kind === "shops" ? "Shops" : kind === "guild" ? "Guild jobs" : "Ores");
    }
    show(L, !!kind);
    return kind ? L.firstChild : null;
  }
  function pkRefresh() {
    // a draft the user has not changed is the message's picks: it follows them (picks changed
    // elsewhere: the desk panel's Clear, another page), and goes with no home of the table on screen,
    // so the next opening starts from the picks as they are then
    if (pk.draft && !pk.touched && !pkSame(pk.draft, pkStored())) { pk.draft = pkOnScreen() ? pkStored() : null; pk.refused = null; pk.gen++; }
    else if (pk.draft && !pk.touched && !pkOnScreen()) pk.draft = null;
    const sc = pk.sort && ORE_COLUMNS.find((c) => c.key === pk.sort.key);
    if (sc && sc.can && !sc.can(pkCtx())) { pk.sort = null; pk.scrollReset = true; pk.gen++; }
    ctRefresh();
    gtRefresh();
    btRefresh();
    const lr = pkLayerRoot();
    if (lr && pk.layer === "table") homeSync(lr, "layer");
    else if (lr && pk.layer === "places" && (pk.placesKey !== placesKey() || pk.placesGen !== pk.gen)) placesDraw(lr);
    else if (lr && pk.layer === "contracts") ctHome(lr);
    else if (lr && pk.layer === "goods") gtHome(lr);
    else if (lr && pk.layer === "blueprints") btHome(lr);
    else if (lr && pk.layer === "shops") shHome(lr);
    else if (lr && pk.layer === "guild") gjHome(lr);
    const vr = pk.viewRoot;
    if (vr && vr.isConnected) {
      if (pk.layer) {
        if (vr.firstChild) { vr.textContent = ""; pk.homes.view = null; }
      } else {
        if (!pk.draft) { pk.draft = pkStored(); pk.touched = false; }
        homeSync(vr, "view");
      }
    }
    const bvr = bt.viewRoot;            // stage AC3 part V: the blueprint table in Crafting's place, as the ores' in Mining's
    if (bvr && bvr.isConnected) {
      if (pk.layer) {
        if (bvr.firstChild) { bvr.textContent = ""; if (bt.home && bt.home.root === bvr) bt.home = null; }
      } else {
        if (!bt.draft) { bt.draft = btStored(); bt.touched = false; }
        btHome(bvr);
      }
    }
    pk.scrollReset = false;
    if (pkOnScreen()) catEnsure();
    if (pk.layer === "contracts") ctEnsure();
    if (pk.layer === "goods") gtEnsure();
    if (pk.layer === "shops") shEnsure();
    if (btOnScreen()) btEnsure();
  }
  function pkViewRoot() {              // the table in Mining's place: one node, kept across messages
    if (!pk.viewRoot) pk.viewRoot = h("div", "otab");
    return pk.viewRoot;
  }
  /* The list sent is shown: a message newer than the send carries it and shows the picks. A list equal
     to the stored one is sent to show the picks again over a plan, so equal lists alone prove nothing. */
  function pkSentShown() {
    return !!(pk.sent && pk.p && pk.msgs > pk.sentMsg && pk.p.showing === "picks" && pkSame(pkStored(), pk.sent));
  }
  function renderPicker(b) {
    pk.msgs++;
    pk.p = picksOf(b);
    ctHear();
    gtHear();
    shHear();
    btHear();
    if (!pk.p) {                       // an older service: no picker (the guild jobs need none)
      if (pk.layer !== "guild") pk.layer = null;
      const lr = pkLayerRoot();
      if (lr) gjHome(lr);
      show(ui.panelPicked, false);
      return;
    }
    if (pkSentShown()) pkSentArrived();
    pkPlaceArrived();
    pkRefresh();
    renderPicked();
  }

  // ---------------------------------------------------------------- the contract table (stage CB2 part B1)
  /* The contract table: rulings
     U93, U95. The ore table's component (`otabTable`) over a second spec, CONTRACT_TABLE, with the
     contract catalog's own state `ct` beside the ores' `pk` (one state per catalog: the catalog held,
     its fetch through `catFetch`, the draft, the sort, the filters, the send). A layer only, over the
     view region (`#layer`, kind "contracts"), with Back; opened by `ctOpenTable(view)`, the one way in
     (the desk panel's "Contract table" button; part B2's ways in call it too). The draft is
     [{id: key, q: up_to or null}] in ticked order: page state that survives messages and a view changing
     under the layer, dropped by Back and by a message that carries the list sent. The page places the
     catalog's words and words nothing of a row: a cell is the row's own text; the one tone in the table is
     the group mark's, by the row's `group_tone` alone. Not drawn at all against a payload with no
     `picks.contracts` group (an older service). */
  const ct = {
    g: null,                 // the message's `picks.contracts` group, or null (an older service: no table)
    rev: null,               // the message's `picks.catalog_revs.contracts`
    cat: null,               // the catalog held: {rev, est_from, families_text, rows, filters}
    cstate: "none", cerr: "", cseq: 0, asked: null,   // asked: as the ores' (catEnsure)
    draft: null, touched: false, refused: null,
    sort: null,              // {key, dir}: a head chosen; null: the opening order (the catalog's: by giver, group content last)
    f: { view: null, setting: null, law: null, system: null, taken: null }, solo: true,
    first: new Set(),        // the rows ticked when the table opened: they stand first in the opening order
    sent: null, sending: false, sendTimer: 0, sentMsg: 0,
    gen: 0, home: null, scrollReset: false, rowsAt: 0,
    lead: null,              // the family a Crafting card's FROM row opened the table at: first, and never hidden (AC3 part V)
  };
  function ctStored() {               // the message's picked families, as a draft's entries
    const xs = ct.g && Array.isArray(ct.g.items) ? ct.g.items : [];
    return xs.filter((x) => pkObj(x) && pkStr(x.key)).map((x) => ({ id: x.key, q: pkStr(x.up_to) }));
  }
  function ctMax() { return ct.g && num(ct.g.max) && ct.g.max >= 1 ? Math.floor(ct.g.max) : MAX_PICKS; }
  function ctHear() {                 // a message: the contracts group and the catalog's revision
    ct.g = pk.p ? pkObj(pk.p.contracts) : null;
    const revs = pk.p ? pkObj(pk.p.catalog_revs) : null;
    ct.rev = revs ? pkStr(revs.contracts) : null;
    if (!ct.g && pk.layer === "contracts") pk.layer = null;
    if (ctSentShown()) ctSentArrived();
  }
  function ctRefresh() {              // an untouched draft is the message's picks, and goes with the table off screen
    if (ct.draft && !ct.touched && !pkSame(ct.draft, ctStored())) {
      ct.draft = pk.layer === "contracts" ? ctStored() : null; ct.refused = null; ct.gen++;
    } else if (ct.draft && !ct.touched && pk.layer !== "contracts") ct.draft = null;
  }
  function ctEnsure() {               // fetched once per revision the message names, as the ores' catalog (catEnsure)
    if (!ct.g || ct.cstate === "loading" || ct.cstate === "failed") return;
    if (ct.cstate === "held" && (!ct.rev || ct.rev === ct.cat.rev || ct.rev === ct.asked)) return;
    ct.asked = ct.rev;
    ctLoad();
  }
  function ctLoad() { catFetch(ct, "/api/catalog/contracts", ctModel, "the answer was not a contract table", ctDraw); }
  function ctModel(a) {
    if (!pkObj(a) || !Array.isArray(a.rows)) return null;
    const f = pkObj(a.filters) || {};
    const list = (x) => (Array.isArray(x) ? x.filter((v) => pkStr(v)) : []);
    return { rev: pkStr(a.rev), est_from: pkStr(a.est_from), families_text: pkStr(a.families_text),
             rows: a.rows.filter((r) => pkObj(r) && pkStr(r.key)),
             filters: { view: list(f.view), setting: list(f.setting), law: list(f.law), system: list(f.system), taken: list(f.taken) } };
  }

  // ---- its columns (the only code that reads a contract catalog row's cells)
  const ctText = (k) => (r) => pkStr(r[k]);
  function ctMark(r, words) {         // the group mark: toned by the row's `group_tone` alone
    const warn = r.group_tone === "warn";
    const m = h("span", "crow__mark" + (warn ? "" : " crow__mark--plain"), icon(warn ? "warn" : "dot"), words || null);
    if (words) m.title = words;
    return m;
  }
  function ctSolo(r) {                // the solo scale's word, then the group mark with `group_text`
    const s = pkObj(r.solo), words = s ? pkStr(s.text) : null;
    const mark = pkStr(r.group_text) ? ctMark(r, r.group_text) : null;
    return words || mark ? [words, words && mark ? " " : null, mark] : null;
  }
  const ctFig = (x, k) => (pkObj(x) && num(x[k]) ? x[k] : null);
  const ctGuild = (k) => (r) => (pkObj(r.guild) ? pkStr(r.guild[k]) : null);   // what the row's guild asks and gives (T1076)
  const ctGuilds = (rows) => rows.some((r) => pkObj(r.guild));
  const CONTRACT_COLUMNS = [
    { key: "giver", head: "Giver", dir: 1, hcls: "", ccls: "crow__giver clamp1", sort: ctText("giver"), cell: ctText("giver") },
    { key: "shape", head: "Shape", dir: 1, hcls: "", ccls: "crow__shape clamp1", sort: ctText("shape"), cell: ctText("shape") },
    { key: "setting", head: "Setting", dir: 1, hcls: "", ccls: "crow__set clamp1", sort: ctText("setting"), cell: ctText("setting") },
    { key: "law", head: "Law", dir: 1, hcls: "crow__w2", ccls: "crow__set crow__w2 clamp1", sort: ctText("law"), cell: ctText("law") },
    { key: "contracts", head: "Contracts", dir: -1, hcls: "colh--num", ccls: "crow__n num", sort: (r) => pkNum(r.contracts), cell: ctText("contracts") },
    { key: "pay", head: "Pay", dir: 1, hcls: "", ccls: "crow__pay clamp1", sort: ctText("pay"), cell: ctText("pay") },
    { key: "rank", head: "Rank", dir: 1, hcls: "crow__w1", ccls: "crow__set crow__w1 clamp1", sort: (r) => (num(r.rank_min) ? r.rank_min : null), cell: ctText("rank") },
    { key: "marks", head: "Marked", dir: 1, hcls: "crow__w2", ccls: "crow__set crow__w2 clamp1", sort: ctText("marks"), cell: ctText("marks") },
    { key: "rep", head: "Rep", dir: 1, hcls: "crow__w2", ccls: "crow__set crow__w2 clamp1", sort: ctText("rep"), cell: ctText("rep") },
    // the second line: Site's head only (its lines stand under line 1), then the labelled fields
    { key: "site", head: null, dir: 1, sort: (r) => { const s = pkObj(r.site); return s ? pkStr(s.text) : null; }, cell: () => null,
      line2: { label: "Site", drop: 9, field: false } },
    { key: "solo", head: null, dir: 1, sort: (r) => ctFig(r.solo, "worst"), cell: ctSolo, line2: { label: "Solo", drop: 8 } },
    { key: "rank", head: null, dir: 1, sort: (r) => (num(r.rank_min) ? r.rank_min : null), cell: ctText("rank"),
      line2: { label: "Rank", drop: 7, fcls: "crow__n1", hcls: "crow__n1" } },
    { key: "guild", head: null, dir: 1, when: ctGuilds, sort: (r) => ctFig(r.guild, "rank_min"), cell: ctGuild("rank"), line2: { label: "Guild rank", drop: 6.5 } },
    { key: "law", head: null, dir: 1, sort: ctText("law"), cell: ctText("law"), line2: { label: "Law", drop: 6, fcls: "crow__n2", hcls: "crow__n2" } },
    { key: "marks", head: null, dir: 1, sort: ctText("marks"), cell: ctText("marks"), line2: { label: "Marked", drop: 5, fcls: "crow__n2", hcls: "crow__n2" } },
    { key: "rep", head: null, dir: 1, sort: ctText("rep"), cell: ctText("rep"), line2: { label: "Rep", drop: 4, fcls: "crow__n2", hcls: "crow__n2" } },
    { key: "guild_rep", head: null, dir: 1, when: ctGuilds, sort: ctGuild("rep"), cell: ctGuild("rep"), line2: { label: "Guild rep", drop: 3.5 } },
    { key: "blueprints", head: null, dir: 1, sort: ctText("blueprints"), cell: ctText("blueprints"), line2: { label: "Blueprints", drop: 3 } },
    { key: "systems", head: null, dir: 1, sort: ctText("systems"), cell: ctText("systems"), line2: { label: "Systems", drop: 2 } },
  ];
  /* Where a guild hall's board hands it out (T1076): the words, how far the job lies from the board, and
     indoors or open, from a row's or a card's `taken`; null for a family of the mobiGlas (and an older service). */
  function takenWords(x, first) {
    const k = pkObj(x);
    return k && pkStr(k[first]) ? [k[first], k.job, k.where].filter((w) => pkStr(w)).join(" · ") : null;
  }
  function ctLines(r) {               // where it is taken; an on-foot row's site lines (the cell's `text`, `own_text`) and `harm`, plain
    const s = pkObj(r.site);
    const line = (ic, words) => (pkStr(words) ? h("span", "cln", icon(ic), t("span", "cln__t", words, 2)) : null);
    const xs = [line("flag", takenWords(r.taken, "text")), s ? line("pin", s.text) : null, s ? line("walk", s.own_text) : null,
                line("x", r.harm)].filter(Boolean);
    return xs.length ? h("p", "crow__site", xs) : null;
  }
  function ctTiers(r, up, on) {       // "Up to": Any, then the row's own tiers, each with its count
    const name = "u-" + (++otabSeq);
    const tiers = Array.isArray(r.tiers) ? r.tiers.filter((x) => pkObj(x) && pkStr(x.tier)) : [];
    const opt = (v, words, count, group) => {
      const inp = h("input", "");
      inp.type = "radio";
      inp.name = name;
      inp.checked = v === up;
      inp.addEventListener("change", () => { if (inp.checked) on.quality(r.key, v); });
      const b = h("label", "seg__b", inp, words, pkStr(count) ? h("span", "seg__n", "· " + count) : null,
                  group === "all" || group === "some" ? ctMark(r, null) : null);
      if (v) b.dataset.tier = v;
      return b;
    };
    const seg = h("div", "seg", opt(null, "Any", r.contracts, null), tiers.map((x) => opt(x.tier, pkStr(x.word) || x.tier, x.contracts, x.group)));
    seg.setAttribute("role", "radiogroup");
    return h("div", "orow__q", h("span", "cap", "Up to"), seg);
  }
  function ctOpen(rows, ctx) {        // the catalog's order (by giver, group content last), the rows ticked at the opening first;
    const first = ctx.first || new Set();   // opened from a FROM row, that family's row before them all (`ctx.lead`)
    const isLead = (r) => !!ctx.lead && r.key === ctx.lead;
    return rows.filter(isLead).concat(rows.filter((r) => !isLead(r) && first.has(r.key)), rows.filter((r) => !isLead(r) && !first.has(r.key)));
  }
  const CONTRACT_TABLE = { columns: CONTRACT_COLUMNS, id: (r) => r.key,
                           name: (r) => [pkStr(r.giver), pkStr(r.shape)].filter(Boolean).join(" · ") || r.key,
                           can: (r) => r.pickable === true, open: ctOpen, marked: () => "giver",
                           choice: ctTiers, lines: ctLines, rowCls: (r) => (r.group === "all" ? "orow--group" : "") };
  function ctKeep(r) {                // the filters; "Solo" hides exactly the rows whose `group` is "all"
    const f = ct.f;
    if (ct.lead && r.key === ct.lead) return true;   // the family a FROM row opened the table at: never hidden
    if (f.view && r.view !== f.view) return false;
    if (f.setting && r.setting !== f.setting) return false;
    if (f.law && r.law !== f.law) return false;
    if (f.system && !(pkStr(r.systems) && (", " + r.systems + ", ").includes(", " + f.system + ", "))) return false;
    if (f.taken && !(Array.isArray(r.taken_at) && r.taken_at.includes(f.taken))) return false;
    return !(ct.solo && r.group === "all");
  }

  // ---- its home in the layer: the top (title, the catalog's line, the filters, the count, the send, Back), heads, rows
  function ctSendWords(n) {
    const fams = n === 1 ? "1 family" : n + " families";
    return ct.sending ? "Showing " + fams + "…" : n ? "Show " + fams : "Show families";
  }
  function ctTopKey() {
    return JSON.stringify([ct.cstate, ct.draft ? ct.draft.length : 0, !!ct.refused, ct.sending, ctStored().length === 0, ctMax(), ctLeftOut()]);
  }
  /* Picks the table does not have (stage CB2 part B2): the fixed caption with the
     group's `left_out` as its figure, only above 0, in the table and in "Picked" (the brief's ruling: the mockup's
     sentence is false when `left_out` counts a tier a family no longer has). */
  const CT_LEFT_OUT = "Not in this build's table";
  function ctLeftOut() {
    const n = ct.g ? ct.g.left_out : null;
    return Number.isInteger(n) && n > 0 ? String(n) : null;
  }
  // a way to the contract table is drawn only with a `contracts` picks group in the payload (an older service: none)
  function ctWay(b) {
    const p = picksOf(b);
    return !!(p && pkObj(p.contracts));
  }
  function ctCatalogNamed(b) {        // ... and Combat's only while the contract catalog has a revision (`s6`: the brief table missing)
    const p = picksOf(b), revs = p ? pkObj(p.catalog_revs) : null;
    return ctWay(b) && !!(revs && pkStr(revs.contracts));
  }
  function ctTop() {
    const held = ct.cstate === "held";
    const title = h("div", "otab__title", h("h1", "act__kind", icon("flag"), "Contracts"));
    const top = h("div", "otab__top", title);
    const back = pkButton("pbtn--quiet" + (held ? "" : " pbtn--sm"), "x", "Back", (e) => { if (e.detail < 2) ctBack(); });
    if (!held) { title.appendChild(back); return top; }
    if (ct.cat.families_text) title.appendChild(h("p", "otab__place", h("span", "otab__src", ct.cat.families_text)));
    if (ct.cat.est_from) title.appendChild(h("span", "asof", "est.: " + ct.cat.est_from));
    const seg = (name, vals, word) => {
      if (!vals.length) return null;
      const s = h("div", "seg");
      s.setAttribute("role", "radiogroup");
      s.dataset.filter = name;
      for (const v of vals.concat([null])) {
        const inp = h("input", "");
        inp.type = "radio";
        inp.name = "c-" + name;
        inp.checked = ct.f[name] === v;
        inp.addEventListener("change", () => { if (inp.checked) ctFilter(name, v); });
        const b = h("label", "seg__b", inp, v === null ? "All" : word ? word(v) : v);
        if (v !== null) b.dataset.value = v;
        s.appendChild(b);
      }
      return s;
    };
    const F = ct.cat.filters;
    const solo = h("input", "");
    solo.type = "checkbox";
    solo.checked = ct.solo;
    solo.addEventListener("change", () => ctFilter("solo", solo.checked));
    const soloSeg = h("div", "seg", h("label", "seg__b", solo, "Solo"));
    soloSeg.dataset.filter = "solo";
    const n = ct.draft ? ct.draft.length : 0;
    const send = pkButton("otab__send", "check", ctSendWords(n), (e) => ctSend(e.currentTarget, e));
    send.disabled = n === 0 || ct.sending;
    const brk = h("span", "otab__brk");
    brk.setAttribute("aria-hidden", "true");
    top.appendChild(h("div", "otab__bar", seg("view", F.view, (v) => VIEW_LABEL[v] || v), seg("setting", F.setting), back, brk,
                      seg("law", F.law), seg("system", F.system), F.taken.length ? h("span", "otab__seg", h("span", "cap", "Taken at"), seg("taken", F.taken)) : null, soloSeg,
                      h("p", "otab__count" + (ct.refused ? " otab__count--full" : ""), h("b", "num", String(n)), " of " + ctMax() + " picked"),
                      send));
    const left = ctLeftOut();
    if (left) top.appendChild(h("p", "otab__left", icon("dot"), h("span", "", CT_LEFT_OUT + ":"), h("span", "num", left)));
    if (!ctStored().length && !n) {
      top.appendChild(h("p", "otab__first", "Tick up to six families to see them as cards on Combat, each with a hardest tier if you want one."));
    }
    return top;
  }
  const ctOn = {
    tick(id, name, e) {
      if (notTaken(e, ct.rowsAt) || !ct.draft) return;
      const i = ct.draft.findIndex((d) => d.id === id);
      if (i >= 0) { ct.draft.splice(i, 1); ct.refused = null; }
      else if (ct.draft.length >= ctMax()) ct.refused = id;     // refused in place; the draft keeps its six
      else { ct.draft.push({ id: id, q: null }); ct.refused = null; }
      ct.touched = true;
      ctDraw();
    },
    quality(id, q) {                  // the tier chosen: its key ("VeryHard"), or null for any
      const d = ct.draft && ct.draft.find((x) => x.id === id);
      if (!d) return;
      d.q = q;
      ct.touched = true;
      const was = ct.refused;
      ct.refused = null;
      if (was) ctDraw();
    },
    sort(c, e) {
      if (notTaken(e, ct.rowsAt)) return;
      ct.sort = ct.sort && ct.sort.key === c.key ? { key: c.key, dir: -ct.sort.dir } : { key: c.key, dir: c.dir };
      ct.scrollReset = true;
      ctDraw();
    },
  };
  function ctFilter(name, v) {
    if (name === "solo") ct.solo = v; else ct.f[name] = v;
    ct.scrollReset = true;
    ctDraw();
  }
  function ctDraw() { ct.gen++; pkRefresh(); }
  function ctHome(root) {
    const old = ct.home;
    if (old && old.root === root && old.gen === ct.gen && root.firstChild) {
      const key = ctTopKey();         // a message: the top alone, when what it shows changed
      if (key !== old.topKey) { const top = ctTop(); old.top.replaceWith(top); old.top = top; old.topKey = key; }
      return;
    }
    const keep = old && old.root === root && old.tb && !ct.scrollReset ? old.tb.rows.scrollTop : 0;
    root.textContent = "";
    const hm = { root: root, gen: ct.gen, top: ctTop(), topKey: ctTopKey(), tb: null };
    ct.home = hm;
    root.appendChild(hm.top);
    ct.scrollReset = false;
    if (ct.cstate !== "held") { root.appendChild(otabState(ct, "contract table", ctLoad)); return; }
    const st = { sort: ct.sort, draft: ct.draft || [], refused: ct.refused, keep: ctKeep };
    hm.tb = otabTable(CONTRACT_TABLE, ct.cat.rows, st, { first: ct.first, lead: ct.lead }, ctOn);
    root.append(hm.tb.heads, hm.tb.rows);
    hm.tb.rows.scrollTop = keep;
    ct.rowsAt = Date.now();
  }

  // ---- opening, closing, the send
  /* The one way in: the layer over the view region, the view filter on `view` ("combat" from Combat, null for
     all from the desk panel and the tracker), the other filters on all, "Solo" on. */
  /* `family` (stage AC3 part V): a Crafting card's FROM row, the door into the table at that family. The table then opens as
     from the desk panel (every filter on all, "Solo" on), its chosen sort cleared, with the row whose key is `family` first,
     before the ticked rows, and never hidden by a filter; a family the catalog lacks puts no row first. Every other door
     passes none, and the table's order is its own again. A pending draft stays as it was; Back returns to the view. */
  function ctOpenTable(view, family) {
    if (!ct.g) return;
    if (!ct.draft) { ct.draft = ctStored(); ct.touched = false; }
    ct.first = new Set(ct.draft.map((d) => d.id));
    ct.f = { view: pkStr(view), setting: null, law: null, system: null, taken: null };
    ct.lead = pkStr(family);
    if (ct.lead) ct.sort = null;
    ct.solo = true;
    ct.refused = null;
    ct.scrollReset = true;
    pk.layer = "contracts";
    ctDraw();
  }
  function ctFromPanel(e) {           // the desk panel's "Contract table"
    if (e && e.detail > 1) return;
    closePanel();
    ctOpenTable(null);
  }
  function ctBack() {                 // Back: the draft is dropped; the sort stays
    ct.lead = null;
    ct.draft = null;
    ct.touched = false;
    ct.refused = null;
    pk.layer = null;
    ctDraw();
  }
  function ctSentShown() {            // a message newer than the send carries the list sent
    return !!(ct.sent && ct.g && pk.msgs > ct.sentMsg && pkSame(ctStored(), ct.sent));
  }
  function ctSentArrived() {
    ct.sent = null;
    ct.sending = false;
    clearTimeout(ct.sendTimer);
    ct.draft = null;
    ct.touched = false;
    ct.refused = null;
    if (pk.layer === "contracts") pk.layer = null;
    ct.gen++;
  }
  async function ctSend(btn, e) {
    if (!ct.draft || !ct.draft.length || ct.sending || busy || (e && e.detail > 1)) return;
    const list = ct.draft.map((d) => ({ id: d.id, q: d.q }));
    ct.sent = list;
    ct.sentMsg = pk.msgs;
    ct.sending = true;
    btn.lastChild.textContent = ctSendWords(list.length);
    let took = false;
    await change("/api/picks/group", { group: "contracts", items: list.map((d) => (d.q ? { key: d.id, up_to: d.q } : { key: d.id })) },
                 btn, "The pick list", () => { took = true; }, e);
    if (!took) {                       // refused, or no answer: the draft stays as it was
      ct.sent = null;
      ct.sending = false;
      // the words were set by hand above, so the top's key (drawn before the send) still matches: set them back
      btn.lastChild.textContent = ctSendWords(ct.draft ? ct.draft.length : 0);
    } else if (ctSentShown()) {
      ctSentArrived();                 // the message came before the answer
    } else {
      clearTimeout(ct.sendTimer);
      ct.sendTimer = setTimeout(() => { ct.sending = false; guarded("picker", pkRefresh); }, CHANGE_HOLD_MS);
    }
    guarded("picker", pkRefresh);
  }

  // ---- the desk panel's Picked part (S5): a list of pick groups, then the actions on all of them
  function renderPicked() {
    if (!pk.p) { show(ui.panelPicked, false); return; }
    show(ui.panelPicked, true);
    const ores = pkStored(), pl = pkPlace();
    const some = ores.length > 0 || !!(pl && pl.from === "pick");
    const pin = pkObj(pk.p.pin);
    const key = JSON.stringify([ores, pl && [pl.spot, pl.name, pl.from, pl.text, pkTownKey(pl)], pk.clearing, ct.g && [ct.g.items, ct.g.text, ct.g.left_out],
                                gt.g && [gt.g.items, gt.g.text, gt.g.left_out, gt.g.can_switch, gt.g.showing],
                                bt.g && [bt.g.items, bt.g.text, bt.g.left_out],
                                pin && [pin.mission, pin.title, pin.text, pin.waiting === true], sh.on]);
    if (key === pk.panelKey) return;
    pk.panelKey = key;
    const grp = (group, label, dd) => {
      const g = h("div", "ppick__grp", h("dt", "cap", label), dd);
      g.dataset.group = group;
      dd.title = dd.textContent;
      return g;
    };
    const words = ores.map((x) => x.id + (x.q !== null ? " " + x.q + "+" : "")).join(", ");
    const src = pl ? (pl.from === "pick" ? pkStr(pl.text) : PICK_SOURCE[pl.from] || null) : null;
    const at = pl ? pkPlaceWords(pl) : null;             // T1081: a town by the name the star map shows, its own after it
    const list = h("dl", "ppick__list",
      grp("ores", "Ores", h("dd", "clamp2", ores.length ? h("span", "ppick__ores", words) : h("span", "ppick__none", "Nothing picked"))),
      grp("place", "Place", h("dd", "clamp1", pl ? [h("b", "", at.name), at.sub ? " · " + at.sub : null, src ? " · " + src : null]
                                                 : "None picked; the log names none")),
      ct.g ? contractsGroup() : null,
      gt.g ? goodsGroup() : null,
      sh.on ? shopsGroup() : null,
      bt.g ? blueprintsGroup() : null,
      pin ? pinGroup(pin) : null);
    const open = pkButton("", "find", some ? "Ore table" : "Pick ores", pkFromPanel);
    const clear = some ? pkButton("pbtn--quiet", "x", "Clear", (e) => pkClear(e.currentTarget, e)) : null;
    for (const b of [open, clear]) if (b && pk.clearing) { b.disabled = true; b.setAttribute("aria-busy", "true"); }
    ui.ppick.textContent = "";
    ui.ppick.append(list, h("div", "ppick__do", open, clear), pk.clearing ? h("p", "ppick__busy", "Clearing…") : "");
  }
  /* The pin's row (stage TR2, U70): the pinned title, the model's
     "Pinned 4:20 PM", or while `waiting` is true the design's fixed caption in its place (U74); a button
     that picks the Contracts view by hand and one that clears the pin. */
  /* The CONTRACTS group (stage CB2 parts B1 and B2): one line for each picked family, its
     `giver`, `shape` and `up_to_word` joined by " · " (a null part left out), with its `taken` (where a guild hall
     hands it out) under it when it has one, then the group's `text` ("Picked 4:10 PM")
     and the left-out line in the pin row's muted `.ppick__when`, then "Contract table" and "Clear" (the group's whole
     list sent as `[]`, through change()). Empty: "Nothing picked" and "Contract table" alone; Clear stays while
     `left_out` counts stored picks the table lacks. Drawn only with a `picks.contracts` group in the payload. */
  function contractsGroup() {
    const items = (Array.isArray(ct.g.items) ? ct.g.items : []).filter((x) => pkObj(x) && pkStr(x.key));
    const left = ctLeftOut();
    const open = pkButton("pbtn--sm", "find", "Contract table", ctFromPanel);
    const clear = items.length || left
      ? pkButton("pbtn--sm pbtn--quiet", "x", "Clear", (e) => change("/api/picks/group", { group: "contracts", items: [] }, e.currentTarget, "The pick list", null, e))
      : null;
    const line = (x) => {               // a board's family says where to take it, under its name (T1076)
      const words = [x.giver, x.shape, x.up_to_word].filter((v) => pkStr(v)).join(" · ") || x.key;
      return pkStr(x.taken) ? h("li", "", t("span", "ppick__fam", words, 1), h("span", "ppick__when", x.taken)) : t("li", "", words, 1);
    };
    const g = h("div", "ppick__grp", h("dt", "cap", "Contracts"),
                h("dd", "", items.length ? h("ul", "ppick__fams", items.map(line)) : h("span", "ppick__none", "Nothing picked"),
                  pkStr(ct.g.text) ? h("span", "ppick__when", ct.g.text) : null,
                  left ? h("span", "ppick__when", CT_LEFT_OUT + ": ", h("span", "num", left)) : null,
                  h("div", "ppick__acts", open, clear)));
    g.dataset.group = "contracts";
    return g;
  }
  const PIN_WAITING = "Waiting: not held in this session";
  function pinGroup(pin) {
    const when = pin.waiting === true ? PIN_WAITING : pkStr(pin.text);
    const open = pkButton("pbtn--sm", "flag", "Contracts", (e) => change("/api/view", { view: "contracts" }, e.currentTarget, "The view", closePanel, e));
    const clear = pkButton("pbtn--sm pbtn--quiet", "x", "Clear", (e) => change("/api/picks/pin", { mission: null }, e.currentTarget, "The pin", null, e));
    const g = h("div", "ppick__grp", h("dt", "cap", "Pin"),
                h("dd", "", pkStr(pin.title) ? t("b", "", pin.title) : null, when ? h("span", "ppick__when", when) : null,
                  h("div", "ppick__acts", open, clear)));
    g.dataset.group = "pin";
    return g;
  }

  // ---------------------------------------------------------------- the goods table (stage CG2 part B1)
  /* The goods table:
     rulings U111, U113. The ore table's component (`otabTable`) over a third spec, GOODS_TABLE, with the goods
     catalog's own state `gt` beside the ores' `pk` and the contracts' `ct` (one state per catalog: the catalog held,
     its fetch through `catFetch`, the draft, the sort, the filters, the send). A layer only, over the view region
     (`#layer`, kind "goods"), with Back; opened by `gtOpenTable()`, the one way in of part B1 (the desk panel's
     "Goods table"; part B2's ways in call it too). The draft is [{id: key, q: null}] in ticked order, at most
     `picks.goods.max`: page state that survives messages and a view changing under the layer, dropped by Back and
     by a message that carries the list sent; the send is `POST /api/picks/group` with
     `{"group": "goods", "items": [{"key"}]}`. The page places the catalog's words and words nothing of a row: a
     figure is drawn as sent, with its own day in brackets when it has one; the only look by a number is a margin
     below 0, muted. "The here" is `picks.goods.here`, a key of each row's `at`: its line (two columns from 1700 px)
     and the filters "Sold here" (a row whose `at[here].buy` is not null: the terminal sells it) and "Bought here"
     (`at[here].sell` not null) stand only while it is not null. Not drawn at all against a payload with no
     `picks.goods` group or no `goods` key in `picks.catalog_revs` (an older service: no door, no table). */
  const gt = {
    g: null,                 // the message's `picks.goods` group, or null (an older service: no table)
    rev: null,               // the message's `picks.catalog_revs.goods`
    here: null, hereName: null,   // `picks.goods.here` (a key of a row's `at`) and `here_name`
    cat: null,               // the catalog held: {rev, prices_from, goods_text, rows}
    cstate: "none", cerr: "", cseq: 0, asked: null,   // asked: as the ores' (catEnsure)
    draft: null, touched: false, refused: null,
    sort: null,              // {key, dir}: a head chosen; null: the opening order (the ticked rows, then the margin)
    f: { system: null, sold: false, bought: false },
    first: new Set(),        // the rows ticked when the table opened: they stand first in the opening order
    sent: null, sending: false, sendTimer: 0, sentMsg: 0,
    gen: 0, home: null, scrollReset: false, rowsAt: 0,
  };
  const GT_LEFT_OUT = "Not in the price table";
  const GT_NO_PRICE = "No price table on this PC: there are no goods to pick.";
  function gtStored() {               // the message's picked goods, as a draft's entries
    const xs = gt.g && Array.isArray(gt.g.items) ? gt.g.items : [];
    return xs.filter((x) => pkObj(x) && pkStr(x.key)).map((x) => ({ id: x.key, q: null }));
  }
  function gtMax() { return gt.g && num(gt.g.max) && gt.g.max >= 1 ? Math.floor(gt.g.max) : MAX_PICKS; }
  function gtHear() {                 // a message: the goods group, the catalog's revision, the place here
    const p = pk.p, revs = p ? pkObj(p.catalog_revs) : null, g = p ? pkObj(p.goods) : null;
    gt.g = g && revs && Object.prototype.hasOwnProperty.call(revs, "goods") ? g : null;
    gt.rev = revs ? pkStr(revs.goods) : null;
    const here = gt.g ? pkStr(gt.g.here) : null;
    if (here !== gt.here) { gt.here = here; gt.gen++; }   // the here line and the filters: the rows drawn afresh
    gt.hereName = gt.g && here ? pkStr(gt.g.here_name) : null;
    if (!gt.g && pk.layer === "goods") pk.layer = null;
    if (gtSentShown()) gtSentArrived();
  }
  function gtRefresh() {              // an untouched draft is the message's picks, and goes with the table off screen
    if (gt.draft && !gt.touched && !pkSame(gt.draft, gtStored())) {
      gt.draft = pk.layer === "goods" ? gtStored() : null; gt.refused = null; gt.gen++;
    } else if (gt.draft && !gt.touched && pk.layer !== "goods") gt.draft = null;
  }
  function gtEnsure() {               // fetched once per revision the message names, as the ores' catalog (catEnsure)
    if (!gt.g || gt.cstate === "loading" || gt.cstate === "failed") return;
    if (gt.cstate === "held" && (!gt.rev || gt.rev === gt.cat.rev || gt.rev === gt.asked)) return;
    gt.asked = gt.rev;
    gtLoad();
  }
  function gtLoad() { catFetch(gt, "/api/catalog/goods", gtModel, "the answer was not a goods table", gtDraw); }
  function gtModel(a) {
    if (!pkObj(a) || !Array.isArray(a.rows)) return null;
    return { rev: pkStr(a.rev), prices_from: pkStr(a.prices_from), goods_text: pkStr(a.goods_text),
             rows: a.rows.filter((r) => pkObj(r) && pkStr(r.key)) };
  }

  // ---- its columns (the only code that reads a goods catalog row's cells)
  const gtVal = (x) => (pkObj(x) && num(x.value) ? x.value : null);
  function gtAt(x) {                  // BUY AT and SELL AT: the price, its day in brackets, the place; none without a price
    if (!pkObj(x) || !pkStr(x.price)) return null;
    return [h("b", "num", x.price), pkStr(x.date) ? [" ", h("span", "fdate", "(" + x.date + ")")] : null, pkStr(x.at) ? " " + x.at : null];
  }
  function gtHereOf(r) {              // the row's entry for the place here, or null
    const at = pkObj(r.at);
    return gt.here && at && Object.prototype.hasOwnProperty.call(at, gt.here) ? pkObj(at[gt.here]) : null;
  }
  const gtFig = (fig, day) => (pkStr(fig) ? fig + (pkStr(day) ? " (" + day + ")" : "") : null);   // a figure with its day, when it has one
  function gtHereLine(r) {            // "you buy 7,300 (Dec 1) · you sell 6,900 (Nov 28)", each half only with its figure
    const x = gtHereOf(r);
    if (!x) return null;
    const b = gtFig(x.buy, x.buy_date), s = gtFig(x.sell, x.sell_date);
    return [b ? "you buy " + b : null, s ? "you sell " + s : null].filter(Boolean).join(" · ") || null;
  }
  function gtSystems(r) {             // "Buy in Stanton · sell in Pyro", a missing half left out
    const b = pkObj(r.buy), s = pkObj(r.sell);
    const bs = b ? pkStr(b.system) : null, ss = s ? pkStr(s.system) : null;
    return [bs ? "Buy in " + bs : null, ss ? (bs ? "sell in " : "Sell in ") + ss : null].filter(Boolean).join(" · ") || null;
  }
  function gtName(r) {                // the name, and "can't be picked" beside it when the row is not pickable
    const n = h("span", "grow__name clamp1", r.key);
    n.title = r.key;
    return [n, r.pickable === true ? null : h("span", "grow__no", "can't be picked")];
  }
  const gtNever = () => false;        // the here columns and the second line's heads do not sort (quiet heads)
  const GOODS_COLUMNS = [
    { key: "key", head: "Goods", dir: 1, hcls: "", ccls: "grow__what", sort: (r) => r.key, cell: gtName },
    { key: "margin", head: "Margin", dir: -1, hcls: "colh--num", ccls: "grow__m num",
      extra: (r) => (gtVal(r.margin) !== null && r.margin.value < 0 ? "grow__m--neg" : ""),
      sort: (r) => gtVal(r.margin), cell: (r) => (pkObj(r.margin) ? pkStr(r.margin.text) : null) },
    { key: "buy", head: "Buy at", dir: 1, hcls: "", ccls: "grow__p clamp1", sort: (r) => gtVal(r.buy), cell: (r) => gtAt(r.buy) },
    { key: "sell", head: "Sell at", dir: -1, hcls: "", ccls: "grow__p clamp1", sort: (r) => gtVal(r.sell), cell: (r) => gtAt(r.sell) },
    { key: "here_buy", head: "Buy here", dir: 1, hcls: "colh--quiet grow__h", ccls: "grow__h num", can: gtNever, sort: () => null,
      cell: (r) => { const x = gtHereOf(r); return x ? gtFig(x.buy, x.buy_date) : null; } },
    { key: "here_sell", head: "Sell here", dir: 1, hcls: "colh--quiet grow__h", ccls: "grow__h num", can: gtNever, sort: () => null,
      cell: (r) => { const x = gtHereOf(r); return x ? gtFig(x.sell, x.sell_date) : null; } },
    // the second line: the here line (under 1700 px), then the systems
    { key: "here", head: null, dir: 1, can: gtNever, sort: () => null, cell: gtHereLine, line2: { label: "Here", drop: 2, fcls: "grow__n2", hcls: "grow__n2" } },
    { key: "systems", head: null, dir: 1, can: gtNever, sort: () => null, cell: gtSystems, line2: { label: "Systems", drop: 1 } },
  ];
  function gtOpen(rows, ctx) {        // the rows ticked at the opening first, then the margin, the highest first; no margin last; ties by name
    const first = ctx.first || new Set();
    const by = (a, b) => {
      const x = gtVal(a.margin), y = gtVal(b.margin);
      if (x === null || y === null) { if (x !== y) return x === null ? 1 : -1; } else if (x !== y) return y - x;
      return pkCmp(a.key, b.key);
    };
    return rows.filter((r) => first.has(r.key)).sort(by).concat(rows.filter((r) => !first.has(r.key)).sort(by));
  }
  const GOODS_TABLE = { columns: GOODS_COLUMNS, id: (r) => r.key, name: (r) => r.key, can: (r) => r.pickable === true,
                        open: gtOpen, marked: () => "margin", choice: () => null, rowCls: () => "grow" };
  function gtKeep(r) {                // the filters: the system on either side; with a place here, Sold here and Bought here
    const f = gt.f, b = pkObj(r.buy), s = pkObj(r.sell);
    if (f.system && !((b && b.system === f.system) || (s && s.system === f.system))) return false;
    if (!gt.here) return true;
    const x = gtHereOf(r);
    if (f.sold && !(x && pkStr(x.buy))) return false;
    return !(f.bought && !(x && pkStr(x.sell)));
  }
  function gtSystemsOf(rows) {        // the systems the rows name on either side, A to Z
    const all = new Set();
    for (const r of rows) for (const x of [pkObj(r.buy), pkObj(r.sell)]) if (x && pkStr(x.system)) all.add(x.system);
    return Array.from(all).sort(pkCmp);
  }

  // ---- its home in the layer: the top (title, the catalog's line, the filters, the count, the send, Back), heads, rows
  function gtSendWords(n) {
    const goods = n === 1 ? "1 good" : n + " goods";
    return gt.sending ? "Showing " + goods + "…" : n ? "Show " + goods : "Show goods";
  }
  function gtLeftOut() {
    const n = gt.g ? gt.g.left_out : null;
    return Number.isInteger(n) && n > 0 ? String(n) : null;
  }
  function gtTopKey() {
    return JSON.stringify([gt.cstate, gt.draft ? gt.draft.length : 0, !!gt.refused, gt.sending, gtStored().length === 0, gtMax(), gtLeftOut(),
                           gt.here, gt.hereName]);
  }
  function gtTop() {
    const held = gt.cstate === "held" && gt.cat.rows.length > 0;
    const title = h("div", "otab__title", h("h1", "act__kind", icon("box"), "Goods"));
    const top = h("div", "otab__top", title);
    const back = pkButton("pbtn--quiet" + (held ? "" : " pbtn--sm"), "x", "Back", (e) => { if (e.detail < 2) gtBack(); });
    if (!held) { title.appendChild(back); return top; }
    // the catalog's count, then the place here when there is one; the prices' source once at the right
    const line = [gt.cat.goods_text, gt.here && gt.hereName ? "at " + gt.hereName : null].filter(Boolean).join(" · ");
    if (line) title.appendChild(h("p", "otab__place", h("span", "otab__src", line)));
    if (gt.cat.prices_from) title.appendChild(h("span", "asof", gt.cat.prices_from));
    const radio = (v) => {
      const inp = h("input", "");
      inp.type = "radio";
      inp.name = "g-sys";
      inp.checked = gt.f.system === v;
      inp.addEventListener("change", () => { if (inp.checked) gtFilter("system", v); });
      const b = h("label", "seg__b", inp, v === null ? "All" : v);
      if (v !== null) b.dataset.value = v;
      return b;
    };
    const systems = gtSystemsOf(gt.cat.rows);
    const sys = systems.length ? h("div", "seg", systems.concat([null]).map(radio)) : null;
    if (sys) { sys.setAttribute("role", "radiogroup"); sys.dataset.filter = "system"; }
    const box = (name, words) => {
      const inp = h("input", "");
      inp.type = "checkbox";
      inp.checked = gt.f[name];
      inp.addEventListener("change", () => gtFilter(name, inp.checked));
      const b = h("label", "seg__b", inp, words);
      b.dataset.value = name;
      return b;
    };
    const here = gt.here ? h("div", "seg", box("sold", "Sold here"), box("bought", "Bought here")) : null;
    if (here) here.dataset.filter = "here";
    const n = gt.draft ? gt.draft.length : 0;
    const send = pkButton("otab__send", "check", gtSendWords(n), (e) => gtSend(e.currentTarget, e));
    send.disabled = n === 0 || gt.sending;
    const brk = h("span", "otab__brk");
    brk.setAttribute("aria-hidden", "true");
    top.appendChild(h("div", "otab__bar", sys, here, back, brk,
                      h("p", "otab__count" + (gt.refused ? " otab__count--full" : ""), h("b", "num", String(n)), " of " + gtMax() + " picked"),
                      send));
    const left = gtLeftOut();
    if (left) top.appendChild(h("p", "otab__left", icon("dot"), h("span", "", GT_LEFT_OUT + ":"), h("span", "num", left)));
    if (!gtStored().length && !n) {
      top.appendChild(h("p", "otab__first", "Tick up to six goods to see them as cards on Cargo: where each is cheapest, where it pays most, and the margin."));
    }
    return top;
  }
  const gtOn = {
    tick(id, name, e) {
      if (notTaken(e, gt.rowsAt) || !gt.draft) return;
      const i = gt.draft.findIndex((d) => d.id === id);
      if (i >= 0) { gt.draft.splice(i, 1); gt.refused = null; }
      else if (gt.draft.length >= gtMax()) gt.refused = id;     // refused in place; the draft keeps its six
      else { gt.draft.push({ id: id, q: null }); gt.refused = null; }
      gt.touched = true;
      gtDraw();
    },
    quality() {},                     // a good has no choice of its own
    sort(c, e) {
      if (notTaken(e, gt.rowsAt)) return;
      gt.sort = gt.sort && gt.sort.key === c.key ? { key: c.key, dir: -gt.sort.dir } : { key: c.key, dir: c.dir };
      gt.scrollReset = true;
      gtDraw();
    },
  };
  function gtFilter(name, v) {
    gt.f[name] = v;
    gt.scrollReset = true;
    gtDraw();
  }
  function gtDraw() { gt.gen++; pkRefresh(); }
  function gtHome(root) {
    root.classList.toggle("otab--here", !!gt.here);
    const old = gt.home;
    if (old && old.root === root && old.gen === gt.gen && root.firstChild) {
      const key = gtTopKey();         // a message: the top alone, when what it shows changed
      if (key !== old.topKey) { const top = gtTop(); old.top.replaceWith(top); old.top = top; old.topKey = key; }
      return;
    }
    const keep = old && old.root === root && old.tb && !gt.scrollReset ? old.tb.rows.scrollTop : 0;
    root.textContent = "";
    const hm = { root: root, gen: gt.gen, top: gtTop(), topKey: gtTopKey(), tb: null };
    gt.home = hm;
    root.appendChild(hm.top);
    gt.scrollReset = false;
    if (gt.cstate !== "held") { root.appendChild(otabState(gt, "goods table", gtLoad)); return; }
    const st = { sort: gt.sort, draft: gt.draft || [], refused: gt.refused, keep: gtKeep };
    const tb = otabTable(GOODS_TABLE, gt.cat.rows, st, { first: gt.first }, gtOn);
    if (!gt.cat.rows.length) {        // no price table: the heads and the line that says so
      root.append(tb.heads, h("div", "otab__state", h("p", "otab__left", GT_NO_PRICE)));
      return;
    }
    hm.tb = tb;
    root.append(tb.heads, tb.rows);
    tb.rows.scrollTop = keep;
    gt.rowsAt = Date.now();
  }

  // ---- opening, closing, the send
  /* The one way in: the layer over the view region, the filters on all, the ticked rows first. */
  function gtOpenTable() {
    if (!gt.g) return;
    if (!gt.draft) { gt.draft = gtStored(); gt.touched = false; }
    gt.first = new Set(gt.draft.map((d) => d.id));
    gt.f = { system: null, sold: false, bought: false };
    gt.refused = null;
    gt.scrollReset = true;
    pk.layer = "goods";
    gtDraw();
  }
  function gtFromPanel(e) {           // the desk panel's "Goods table"
    if (e && e.detail > 1) return;
    closePanel();
    gtOpenTable();
  }
  function gtBack() {                 // Back: the draft is dropped; the sort stays
    gt.draft = null;
    gt.touched = false;
    gt.refused = null;
    pk.layer = null;
    gtDraw();
  }
  function gtSentShown() {            // a message newer than the send carries the list sent
    return !!(gt.sent && gt.g && pk.msgs > gt.sentMsg && pkSame(gtStored(), gt.sent));
  }
  function gtSentArrived() {
    gt.sent = null;
    gt.sending = false;
    clearTimeout(gt.sendTimer);
    gt.draft = null;
    gt.touched = false;
    gt.refused = null;
    if (pk.layer === "goods") pk.layer = null;
    gt.gen++;
  }
  async function gtSend(btn, e) {
    if (!gt.draft || !gt.draft.length || gt.sending || busy || (e && e.detail > 1)) return;
    const list = gt.draft.map((d) => ({ id: d.id, q: null }));
    gt.sent = list;
    gt.sentMsg = pk.msgs;
    gt.sending = true;
    btn.lastChild.textContent = gtSendWords(list.length);
    let took = false;
    await change("/api/picks/group", { group: "goods", items: list.map((d) => ({ key: d.id })) }, btn, "The pick list", () => { took = true; }, e);
    if (!took) {                       // refused, or no answer: the draft stays as it was
      gt.sent = null;
      gt.sending = false;
      btn.lastChild.textContent = gtSendWords(gt.draft ? gt.draft.length : 0);
    } else if (gtSentShown()) {
      gtSentArrived();                 // the message came before the answer
    } else {
      clearTimeout(gt.sendTimer);
      gt.sendTimer = setTimeout(() => { gt.sending = false; guarded("picker", pkRefresh); }, CHANGE_HOLD_MS);
    }
    guarded("picker", pkRefresh);
  }
  function gtFromView(e) {            // Cargo's quiet control in the head (G6, G7) and buy-here's head (G3)
    if (e && e.detail > 1) return;
    gtOpenTable();
  }
  /* The views' way in stands only with a goods group and a goods catalog of a revision (`picks.catalog_revs.goods`
     not null): before the catalogs are built, or when the goods catalog could not be built, the service sends it null
     (service._build_catalogs). The desk panel's door needs only the group (`gt.g`). */
  function gtCatalogNamed(b) {
    const p = picksOf(b), revs = p ? pkObj(p.catalog_revs) : null;
    return !!(p && pkObj(p.goods) && revs && pkStr(revs.goods));
  }
  /* "Picked"'s GOODS group (stage CG2 part B2): one line of the picked goods'
     `key`s joined by ", " (on up to two lines, whole in its title), the group's `text` ("Picked 4:11 PM") and the left-out
     line (the table's fixed caption with `left_out` as its figure, only above 0) in the pin row's muted `.ppick__when`,
     then "Goods table", "Clear" (the group's whole list sent as `[]`, through change()) and, exactly while
     `can_switch`, part A2's switch ("Show my picks" while the plan shows, "Show the plan" while the picks do; one
     `POST /api/picks/group/show`, the page changing on the next message). Empty: "Nothing picked" and "Goods table"
     alone; Clear stays while `left_out` counts stored picks the table lacks. Drawn only with the goods table's way in
     (`gt.g`). */
  function goodsGroup() {
    const items = (Array.isArray(gt.g.items) ? gt.g.items : []).filter((x) => pkObj(x) && pkStr(x.key));
    const left = gtLeftOut();
    const open = pkButton("pbtn--sm", "find", "Goods table", gtFromPanel);
    const clear = items.length || left
      ? pkButton("pbtn--sm pbtn--quiet", "x", "Clear", (e) => change("/api/picks/group", { group: "goods", items: [] }, e.currentTarget, "The pick list", null, e))
      : null;
    const sw = cgSwitchFor(gt.g);
    const swb = sw ? pkButton("pbtn--sm pbtn--quiet", "live", sw.text,
                              (e) => change("/api/picks/group/show", { group: "goods", show: sw.show }, e.currentTarget, "The view", null, e)) : null;
    const g = h("div", "ppick__grp", h("dt", "cap", "Goods"),
                h("dd", "", items.length ? t("span", "ppick__goods", items.map((x) => x.key).join(", "), 2) : h("span", "ppick__none", "Nothing picked"),
                  pkStr(gt.g.text) ? h("span", "ppick__when", gt.g.text) : null,
                  left ? h("span", "ppick__when", GT_LEFT_OUT + ": ", h("span", "num", left)) : null,
                  h("div", "ppick__acts", open, clear, swb)));
    g.dataset.group = "goods";
    return g;
  }

  // ---------------------------------------------------------------- the shops table (T1079)
  /* The shops table, beside Goods in the desk panel ("Shops table") and from Now's block of the place the user is at
     ("Shops here"): a layer over the view region (`#layer`, kind "shops"), with Back, over the shop catalog
     (`GET /api/catalog/shops`, STATE.md "The shop catalog") and its own state `sh`. It picks nothing and sends nothing:
     no ticks, no draft. Two lists of one table: Shops (each with its place, its deck, what it sells) and Things (each
     with its cheapest price in what is shown, where, how many sell it, the report's day). One search box finds in both:
     each list's count stands in its switch. A shop's row opens its goods (the Things list of that shop alone, `f.shop`);
     a thing's row opens its sellers in place, the ones where the user is first, then the cheapest first. The system and
     "At <place>" narrow both lists, and a thing's price is then the cheapest inside them. At most SH_ROWS rows are drawn:
     the last line says how many more there are. Every price is a player's report (UEX): its day stands with it, and
     "before 5.0" when the patch is newer than the report (the catalog's `old_text` and days). Not drawn against a
     service whose `picks.catalog_revs` has no `shops`. */
  const sh = {
    on: false, rev: null,    // `picks.catalog_revs.shops`
    cat: null, cstate: "none", cerr: "", cseq: 0, asked: null,
    list: "things",          // the list shown: "shops" or "things"
    f: { system: null, here: null, shop: null, q: "" },   // here: {place, name} while "At ..." is on; shop: an index
    place: null,             // {place, name}: where the user is, when shops are known there
    sort: { shops: null, things: null },
    open: null,              // the thing whose sellers are shown
    find: null, gen: 0, home: null, scrollReset: false, rowsAt: 0,
  };
  const SH_ROWS = 120;                // rows drawn at once
  const SH_SELLERS = 14;              // a thing's sellers listed
  function shHear() {
    const revs = pk.p ? pkObj(pk.p.catalog_revs) : null;
    sh.on = !!revs && Object.prototype.hasOwnProperty.call(revs, "shops");
    sh.rev = revs ? pkStr(revs.shops) : null;
    if (!sh.on && pk.layer === "shops") pk.layer = null;
  }
  function shEnsure() {
    if (!sh.on || sh.cstate === "loading" || sh.cstate === "failed") return;
    if (sh.cstate === "held" && (!sh.rev || sh.rev === sh.cat.rev || sh.rev === sh.asked)) return;
    sh.asked = sh.rev;
    shLoad();
  }
  function shLoad() { catFetch(sh, "/api/catalog/shops", shModel, "the answer was not a shop table", shDraw); }
  function shModel(a) {
    if (!pkObj(a) || !Array.isArray(a.shops) || !Array.isArray(a.things)) return null;
    const shops = a.shops.filter(pkObj);
    return { rev: pkStr(a.rev), text: pkStr(a.shops_text), from: pkStr(a.prices_from), old: pkStr(a.old_text), days: Array.isArray(a.days) ? a.days : [],
             shops: shops.map((s, i) => ({ i: i, s: s, find: [s.name, s.at, s.deck, s.sells].map(pkStr).filter(Boolean).join(" ").toLowerCase() })),
             things: a.things.filter((t) => pkObj(t) && pkStr(t.name) && Array.isArray(t.rows) && t.rows.every((x) => shops[x[0]]))
               .map((t) => ({ t: t, find: (t.name + " " + (pkStr(t.kind) || "")).toLowerCase() })) };
  }
  function shDay(i) {                 // a report's day in words, "before 5.0" after it when it is
    const d = sh.cat.days[i];
    return Array.isArray(d) && pkStr(d[0]) ? d[0] + (d[1] === true && sh.cat.old ? " · " + sh.cat.old : "") : null;
  }
  const shShop = (i) => sh.cat.shops[i].s;
  const shPlaceOf = (s) => [pkStr(s.at), pkStr(s.deck)].filter(Boolean).join(" · ");
  function shIn(i) {                  // the shop is inside what the filters leave
    const f = sh.f, s = shShop(i);
    if (f.shop !== null) return i === f.shop;
    return (!f.system || s.system === f.system) && (!f.here || s.place === f.here.place);
  }
  function shShops() {
    const q = sh.f.q.trim().toLowerCase(), f = sh.f;
    return sh.cat.shops.filter((x) => (!f.system || x.s.system === f.system) && (!f.here || x.s.place === f.here.place) && (!q || x.find.includes(q)));
  }
  function shThings() {               // each thing with a seller inside the filters: its cheapest there and their count
    const q = sh.f.q.trim().toLowerCase(), all = sh.f.shop === null && !sh.f.system && !sh.f.here, out = [];
    const ok = sh.cat.shops.map((x) => shIn(x.i));
    for (const x of sh.cat.things) {
      if (q && !x.find.includes(q)) continue;
      const rows = all ? x.t.rows : x.t.rows.filter((r) => ok[r[0]]);
      if (rows.length) out.push({ t: x.t, best: rows[0], n: rows.length });
    }
    return out;
  }
  const shVal = (x) => pkNum(x.best[1]);
  const shElse = (x) => x.t.rows.find((r) => r[0] !== sh.f.shop) || null;      // on one shop's list: the cheapest of the others
  const SHOP_COLUMNS = [
    { key: "name", head: "Shop", dir: 1, hcls: "", ccls: "brow__what", sort: (x) => x.s.name,
      cell: (x) => [t("span", "brow__name", x.s.name, 1), pkStr(x.s.sells) ? t("span", "brow__kind", x.s.sells, 1) : null] },
    { key: "at", head: "Place", dir: 1, hcls: "", ccls: "brow__what", sort: (x) => pkStr(x.s.at),
      cell: (x) => (sh.f.here && pkStr(x.s.deck) ? t("span", "srow__at", x.s.deck, 2)      // one place: its decks alone
                    : [t("span", "srow__at", x.s.at || "?", 1), pkStr(x.s.deck) ? t("span", "brow__kind", x.s.deck, 1) : null]) },
    { key: "n", head: "Goods", dir: -1, hcls: "colh--num", ccls: "srow__n num", sort: (x) => x.s.n || null, cell: (x) => (x.s.n ? String(x.s.n) : "–") },
    { key: "day", head: "Reported", dir: 1, hcls: "", ccls: "srow__day", sort: (x) => (num(x.s.day) ? x.s.day : null),
      cell: (x) => shDay(x.s.day) || "no report" },
  ];
  const THING_COLUMNS = [
    { key: "name", head: "Thing", dir: 1, hcls: "", ccls: "brow__what", sort: (x) => x.t.name,
      cell: (x) => [t("span", "brow__name", x.t.name, 1), pkStr(x.t.kind) ? t("span", "brow__kind", x.t.kind, 1) : null] },
    { key: "price", head: "Price", dir: 1, hcls: "colh--num", ccls: "srow__price num", sort: shVal, cell: (x) => x.best[1] },
    { key: "at", head: "Where", dir: 1, hcls: "", ccls: "brow__what", sort: (x) => pkStr(shShop(x.best[0]).at),
      cell: (x) => [t("span", "srow__at", shShop(x.best[0]).name, 1), t("span", "brow__kind", shPlaceOf(shShop(x.best[0])) || "?", 1)] },
    { key: "n", head: "Sellers", dir: -1, hcls: "colh--num", ccls: "srow__n num", sort: (x) => x.t.rows.length,      // everywhere
      cell: (x) => String(x.t.rows.length) },
    { key: "day", head: "Reported", dir: 1, hcls: "", ccls: "srow__day", sort: (x) => (num(x.best[2]) ? x.best[2] : null),
      cell: (x) => shDay(x.best[2]) || "?" },
  ];
  // one shop's goods: every row is of that shop, so the place column says where else it is sold, the cheapest of them
  const GOODS_OF_SHOP = THING_COLUMNS.map((c) => (c.key !== "at" ? c : Object.assign({}, c, { head: "Cheapest elsewhere",
    sort: (x) => { const r = shElse(x); return r ? pkNum(r[1]) : null; },
    cell: (x) => {
      const r = shElse(x), s = r ? shShop(r[0]) : null;
      return s ? [h("span", "srow__at num", r[1]), t("span", "brow__kind", shPlaceOf(s) + " · " + s.name, 1)] : h("span", "brow__kind", "only here, as reported");
    } })));
  const SHOPS_TABLE = {
    shops: { columns: SHOP_COLUMNS, name: (x) => x.s.name, open: (rows) => rows, marked: () => "at" },
    things: { columns: THING_COLUMNS, name: (x) => x.t.name, open: (rows) => rows, marked: () => "name" },
    goods: { columns: GOODS_OF_SHOP, name: (x) => x.t.name, open: (rows) => rows, marked: () => "name" },
  };
  const shSpec = () => SHOPS_TABLE[sh.list === "things" && sh.f.shop !== null ? "goods" : sh.list];
  /* A thing's sellers, under its row: where the user is first, then the cheapest first; of one price, the user's own
     system first, then the newest report. */
  function shSellers(x) {
    const here = sh.place ? sh.place.place : null, mine = here === null ? null : (sh.cat.shops.find((y) => y.s.place === here) || { s: {} }).s.system;
    const at = (r) => here !== null && shShop(r[0]).place === here;
    const far = (r) => (at(r) ? 0 : 1), off = (r) => (mine && shShop(r[0]).system === mine ? 0 : 1), old = (r) => (num(r[2]) ? r[2] : 9999);
    const rows = x.t.rows.slice().sort((a, b) => far(a) - far(b) || pkNum(a[1]) - pkNum(b[1]) || off(a) - off(b) || old(a) - old(b));
    const more = rows.length - SH_SELLERS;
    const list = h("ul", "sellers", rows.slice(0, SH_SELLERS).map((r) => {
      const s = shShop(r[0]);
      return h("li", "seller" + (at(r) ? " seller--here" : ""), h("b", "num", r[1]),
               t("span", "seller__at", [s.name, shPlaceOf(s), pkStr(s.system)].filter(Boolean).join(" · "), 1),
               h("span", "seller__day", shDay(r[2]) || "?"));
    }));
    if (more > 0) list.appendChild(h("li", "seller seller--more", "+" + more + (more === 1 ? " more seller" : " more sellers") + " at the same price or more"));
    return list;
  }
  function shRow(x) {
    const shops = sh.list === "shops", spec = shSpec();
    const open = !shops && sh.open === x.t.key;
    const btn = h("button", "srow__go" + (shops ? " srow__go--in" : open ? " srow__go--open" : ""), icon("down"));
    btn.type = "button";
    btn.setAttribute("aria-label", shops ? "What " + x.s.name + " sells" : "Who sells " + x.t.name);
    if (!shops) btn.setAttribute("aria-expanded", String(open));
    const row = h("div", "orow srow" + (open ? " srow--open" : ""), btn, otabFirst(spec.columns).map((c) => otabCell(c, x, null)));
    row.dataset.id = shops ? x.s.key : x.t.key;
    row.addEventListener("click", (e) => {
      if (notTaken(e, sh.rowsAt) || (e.target.closest && e.target.closest(".sellers"))) return;
      if (shops) shOpenShop(x);
      else { sh.open = open ? null : x.t.key; shRows(true); }
    });
    if (open) row.appendChild(shSellers(x));
    return row;
  }
  function shTable() {
    const spec = shSpec(), rows = sh.list === "shops" ? shShops() : shThings();
    const st = { sort: sh.sort[sh.list], draft: [], refused: null };
    const all = otabOrder(spec, rows, st, null);
    const shown = all.slice(0, SH_ROWS);
    const box = h("div", "otab__rows");
    for (const x of shown) box.appendChild(shRow(x));
    if (all.length > shown.length) box.appendChild(h("p", "srow__more", "+" + (all.length - shown.length).toLocaleString("en-US") + " more: type a part of the name to find one"));
    if (!all.length) box.appendChild(shNone());
    return { heads: otabHeads(spec, spec.columns, st, null, { sort: shSort }), rows: box };
  }
  function shNone() {                 // nothing in this list: what to do about it
    const shop = sh.f.shop !== null ? shShop(sh.f.shop) : null;
    if (shop && !shop.n && !sh.f.q) {
      const trades = /commodit|raw ore/.test(pkStr(shop.sells) || "");
      return h("div", "otab__state", h("p", "otab__left", trades ? "It trades commodities: their prices are in the Goods table" : "No player has reported what it sells"),
               trades && gt.g ? pkButton("pbtn--sm", "find", "Goods table", (e) => { if (e.detail < 2) gtOpenTable(); }) : null);
    }
    const other = sh.f.shop !== null ? 0 : (sh.list === "shops" ? shThings() : shShops()).length;
    const words = sh.list === "shops" ? "No shop matches" : "Nothing sold matches";
    return h("div", "otab__state", h("p", "otab__left", words),
             other ? pkButton("pbtn--sm", "find", "See the " + (sh.list === "shops" ? (other === 1 ? "thing" : other + " things") : other === 1 ? "shop" : other + " shops")
                                                        + (other === 1 ? " that does" : " that do"),
                              (e) => { if (e.detail < 2) shList(sh.list === "shops" ? "things" : "shops"); }) : null);
  }
  function shSort(c, e) {
    if (notTaken(e, sh.rowsAt)) return;
    const s = sh.sort[sh.list];
    sh.sort[sh.list] = s && s.key === c.key ? { key: c.key, dir: -s.dir } : { key: c.key, dir: c.dir };
    shDrawTop();
  }
  function shOpenShop(x) { sh.f.shop = x.i; sh.f.q = ""; sh.find = null; sh.list = "things"; sh.open = null; shDrawTop(); }
  function shList(list) { sh.list = list; sh.open = null; shDrawTop(); }
  function shDrawTop() { sh.scrollReset = true; shDraw(); }
  function shDraw() { sh.gen++; pkRefresh(); }

  function shSeg(filter, name, opts, now, pick) {     // one radio group of the bar
    const seg = h("div", "seg", opts.map((o) => {
      const inp = h("input", "");
      inp.type = "radio";
      inp.name = name;
      inp.checked = now === o.v;
      inp.addEventListener("change", () => { if (inp.checked) pick(o.v); });
      const b = h("label", "seg__b", inp, o.words);
      b.dataset.value = o.v === null ? "all" : o.v;
      return b;
    }));
    seg.setAttribute("role", "radiogroup");
    seg.dataset.filter = filter;
    return seg;
  }
  function shFindBox() {
    if (!sh.find) {
      const inp = h("input", "");
      inp.type = "text";
      inp.placeholder = sh.f.shop !== null ? "Find in this shop" : "Find a thing, a shop or a place";
      inp.setAttribute("aria-label", "Find a thing, a shop or a place");
      inp.autocomplete = "off";
      inp.spellcheck = false;
      inp.value = sh.f.q;
      inp.addEventListener("input", () => { sh.f.q = inp.value; guarded("picker", () => shRows(false)); });
      for (const k of ["keydown", "keypress", "keyup"]) inp.addEventListener(k, (e) => e.stopPropagation());
      sh.find = inp;
    }
    return h("label", "find__box otab__find", icon("find"), sh.find);
  }
  function shTop() {
    const held = sh.cstate === "held";
    const title = h("div", "otab__title", h("h1", "act__kind", icon("sell"), "Shops"));
    const top = h("div", "otab__top", title);
    const back = pkButton("pbtn--quiet" + (held ? "" : " pbtn--sm"), "x", "Back", (e) => { if (e.detail < 2) { pk.layer = null; shDraw(); } });
    if (!held) { title.appendChild(back); return top; }
    if (sh.cat.text) title.appendChild(h("p", "otab__place", h("span", "otab__src", sh.cat.text)));
    title.appendChild(h("span", "asof", sh.cat.from || "No price report on this PC"));
    const bar = h("div", "otab__bar");
    top.appendChild(bar);
    if (sh.f.shop !== null) {          // one shop's goods: its name, and the way back to the shops
      const s = shShop(sh.f.shop);
      bar.append(h("p", "srow__shop", h("b", "", s.name), t("span", "", shPlaceOf(s), 1)),
                 pkButton("pbtn--quiet", "x", "All shops", (e) => { if (e.detail < 2) { sh.f.shop = null; sh.find = null; sh.f.q = ""; shList("shops"); } }));
      if (pkStr(s.sells)) top.appendChild(h("p", "otab__first", "Sells " + s.sells));
    } else {
      const n = { shops: h("i", "srow__cnt num"), things: h("i", "srow__cnt num") };
      sh.counts = n;
      bar.appendChild(shSeg("list", "s-list", [{ v: "things", words: ["Things", n.things] }, { v: "shops", words: ["Shops", n.shops] }], sh.list, shList));
      const systems = Array.from(new Set(sh.cat.shops.map((x) => pkStr(x.s.system)).filter(Boolean))).sort(pkCmp);
      if (!sh.f.here) bar.appendChild(shSeg("system", "s-sys", systems.map((v) => ({ v: v, words: v })).concat([{ v: null, words: "All" }]), sh.f.system,
                                            (v) => { sh.f.system = v; shDrawTop(); }));
      const at = sh.f.here || sh.place;
      if (at) {
        const inp = h("input", "");
        inp.type = "checkbox";
        inp.checked = !!sh.f.here;
        inp.addEventListener("change", () => { sh.f.here = inp.checked ? at : null; sh.f.system = null; shDrawTop(); });
        const seg = h("div", "seg", h("label", "seg__b", inp, "At " + at.name));
        seg.dataset.filter = "here";
        bar.appendChild(seg);
      }
      const brk = h("span", "otab__brk otab__brk--all");
      brk.setAttribute("aria-hidden", "true");
      bar.appendChild(brk);
    }
    bar.append(shFindBox(), back);
    return top;
  }
  function shCounts() {               // each list's count in its switch, as typed
    if (sh.f.shop !== null || !sh.counts) return;
    setText(sh.counts.shops, shShops().length.toLocaleString("en-US"));
    setText(sh.counts.things, shThings().length.toLocaleString("en-US"));
  }
  function shRows(keep) {             // a letter typed, or a row opened: the rows again under the same top
    const hm = sh.home;
    if (!hm || !hm.root.isConnected || !hm.tb || hm.gen !== sh.gen) { shDraw(); return; }
    const y = keep ? hm.tb.rows.scrollTop : 0, tb = shTable();
    hm.tb.heads.replaceWith(tb.heads);
    hm.tb.rows.replaceWith(tb.rows);
    tb.rows.scrollTop = y;
    hm.tb = tb;
    sh.rowsAt = Date.now();
    shCounts();
  }
  function shHome(root) {
    const old = sh.home;
    if (old && old.root === root && old.gen === sh.gen && root.firstChild) return;
    const y = old && old.root === root && old.tb && !sh.scrollReset ? old.tb.rows.scrollTop : 0;
    const had = !!sh.find && document.activeElement === sh.find;
    root.textContent = "";
    root.classList.toggle("otab--things", sh.list === "things");
    const hm = { root: root, gen: sh.gen, tb: null };
    sh.home = hm;
    root.appendChild(shTop());
    sh.scrollReset = false;
    if (sh.cstate !== "held") { root.appendChild(otabState(sh, "shop table", shLoad)); return; }
    hm.tb = shTable();
    root.append(hm.tb.heads, hm.tb.rows);
    hm.tb.rows.scrollTop = y;
    sh.rowsAt = Date.now();
    shCounts();
    if (had && sh.find && sh.find.isConnected) sh.find.focus({ preventScroll: true });
  }
  /* The two ways in: the desk panel's "Shops table" (everything, the Things list) and Now's "Shops here" (the shops of
     the place it names). Every filter starts afresh. */
  function shOpenTable(here) {
    if (!sh.on) return;
    sh.f = { system: null, here: here || null, shop: null, q: "" };
    sh.list = here ? "shops" : "things";
    sh.open = null;
    sh.find = null;
    sh.place = here || (gt.here && gt.hereName ? { place: gt.here, name: gt.hereName } : null);
    pk.layer = "shops";
    shDrawTop();
  }
  function shFromPanel(e) {
    if (e && e.detail > 1) return;
    closePanel();
    shOpenTable(null);
  }
  function shopsGroup() {             // the desk panel's door, after Goods
    const g = h("div", "ppick__grp", h("dt", "cap", "Shops"),
                h("dd", "", h("span", "ppick__when", "What each shop sells, and who sells a thing"), h("div", "ppick__acts", pkButton("pbtn--sm", "find", "Shops table", shFromPanel))));
    g.dataset.group = "shops";
    return g;
  }

  // ---------------------------------------------------------------- the blueprint table (stage AC3 part T)
  /* The blueprint table: the
     AC3 brief's "THE DESIGN", part T. The ore table's component (`otabTable`) over a fourth spec, BLUEPRINT_TABLE,
     with the blueprint catalog's own state `bt` beside `pk`, `ct` and `gt` (one state per catalog: the catalog held,
     its fetch through `catFetch`, the draft, the sort, the filters, the send). A layer over the view region (`#layer`,
     kind "blueprints"), with Back; opened by `btOpenTable()`, from the desk panel's "Blueprint table". The draft is
     [{id: key, q: null}] in ticked order, at most `picks.crafts.max` (4), the fifth refused in its row ("Four at
     most"): page state that survives messages and a view changing under the layer, dropped by Back and by a message
     that carries the list sent. The send is `POST /api/picks/group` with `{"group": "crafts", "items": [{"key"}]}`,
     each key the catalog row's own. The page places the catalog's words and words nothing of a row; its own words are
     the captions and the Quality cell's mark "+". The filters (the kind, the name search, "Has a contract family") are
     on all at every opening, and a ticked row is never hidden (the component's rule). The search box is one input an
     opening (`bt.find`): a draw keeps its focus, its text and its caret, a key typed in it reaches no other handler of
     the page, and a letter draws the heads and the rows again under it, the top kept (`btRows`). The catalog is fetched
     when the table is shown and the page holds none, or `picks.catalog_revs.blueprints` names another; never again
     after a failure but by "Try again". Not drawn at all against a payload with no `picks.crafts` object (an older
     service: no group, no door, no table). */
  const bt = {
    g: null,                 // the message's `picks.crafts` group, or null (an older service: no table)
    rev: null,               // the message's `picks.catalog_revs.blueprints`
    cat: null,               // the catalog held: {rev, blueprints_text, rows}
    cstate: "none", cerr: "", cseq: 0, asked: null,   // asked: as the ores' (catEnsure)
    draft: null, touched: false, refused: null,
    sort: null,              // {key, dir}: a head chosen; null: the opening order (the ticked rows, then by name)
    f: { kind: null, q: "", fam: false },   // kind: null (All), one of BT_KINDS or BT_OTHER
    find: null,              // the search box's input, one an opening
    first: new Set(),        // the rows ticked when the table opened: they stand first in the opening order
    sent: null, sending: false, sendTimer: 0, sentMsg: 0,
    gen: 0, home: null, scrollReset: false, rowsAt: 0,
    viewRoot: null,          // the home in Crafting's place with nothing picked (AC3 part V; kept across messages)
  };
  const BT_LEFT_OUT = "Not in the blueprint table";
  const BT_MAX = 4;                   // `picks.crafts.max` when the group names none
  const BT_KINDS = ["Armor", "Personal weapon", "Ship weapon", "Ship component"];
  const BT_OTHER = "Other";           // the kind filter's last choice: a row whose kind is none of BT_KINDS
  function btStored() {               // the message's picked blueprints, as a draft's entries
    const xs = bt.g && Array.isArray(bt.g.items) ? bt.g.items : [];
    return xs.filter((x) => pkObj(x) && pkStr(x.key)).map((x) => ({ id: x.key, q: null }));
  }
  function btMax() { return bt.g && num(bt.g.max) && bt.g.max >= 1 ? Math.floor(bt.g.max) : BT_MAX; }
  /* The table on screen: the layer, or (stage AC3 part V) the home in Crafting's place, which stands while no layer does
     (one table on screen at a time, as the ore table in Mining's place). The home in the view has no Back. */
  function btInView() { return !!(bt.viewRoot && bt.viewRoot.isConnected) && !pk.layer; }
  function btOnScreen() { return pk.layer === "blueprints" || btInView(); }
  function btViewRoot() {             // the table in Crafting's place: one node, kept across messages
    if (!bt.viewRoot) bt.viewRoot = h("div", "otab otab--bp");
    return bt.viewRoot;
  }
  function btViewOpening() {          // the home comes into Crafting's place: an opening, as the layer's (btOpenTable)
    bt.first = new Set();             // nothing is picked while it stands there
    bt.f = { kind: null, q: "", fam: false };
    bt.find = null;
    bt.refused = null;
    bt.scrollReset = true;
    bt.gen++;
  }
  function btHear() {                 // a message: the crafts group and the catalog's revision
    const p = pk.p, revs = p ? pkObj(p.catalog_revs) : null;
    bt.g = p ? pkObj(p.crafts) : null;
    bt.rev = revs ? pkStr(revs.blueprints) : null;
    if (!bt.g && pk.layer === "blueprints") pk.layer = null;
    if (btSentShown()) btSentArrived();
  }
  function btRefresh() {              // an untouched draft is the message's picks, and goes with the table off screen
    if (bt.draft && !bt.touched && !pkSame(bt.draft, btStored())) {
      bt.draft = btOnScreen() ? btStored() : null; bt.refused = null; bt.gen++;
    } else if (bt.draft && !bt.touched && !btOnScreen()) bt.draft = null;
  }
  function btEnsure() {               // fetched once per revision the message names, as the ores' catalog (catEnsure)
    if (!bt.g || bt.cstate === "loading" || bt.cstate === "failed") return;
    if (bt.cstate === "held" && (!bt.rev || bt.rev === bt.cat.rev || bt.rev === bt.asked)) return;
    bt.asked = bt.rev;
    btLoad();
  }
  function btLoad() { catFetch(bt, "/api/catalog/blueprints", btModel, "the answer was not a blueprint table", btDraw); }
  function btModel(a) {               // a catalog: an object whose `rows` is a list; a row with a text `key` and `name`
    if (!pkObj(a) || !Array.isArray(a.rows)) return null;
    return { rev: pkStr(a.rev), blueprints_text: pkStr(a.blueprints_text),
             rows: a.rows.filter((r) => pkObj(r) && pkStr(r.key) && pkStr(r.name)) };
  }

  // ---- its columns (the only code that reads a blueprint catalog row's cells)
  const btNever = () => false;        // Needs and Quality: heads that cannot be chosen
  const btNone = (r) => !num(r.from_n) || r.from_n <= 0;   // no contract family known to hand it out, or not known
  function btWhat(r) {                // the name on one line; under it kind · slot · size, a null part left out
    const kind = [r.kind, r.slot, r.size].map(pkStr).filter(Boolean).join(" · ");
    return [t("span", "brow__name", r.name, 1), kind ? t("span", "brow__kind", kind, 1) : null];
  }
  const BLUEPRINT_COLUMNS = [
    { key: "name", head: "Blueprint", dir: 1, hcls: "", ccls: "brow__what", sort: (r) => r.name, cell: btWhat },
    { key: "needs", head: "Needs", dir: 1, hcls: "colh--quiet", ccls: "brow__needs clamp2", can: btNever, sort: () => null,
      cell: (r) => pkStr(r.needs) },
    { key: "quality", head: "Quality", dir: 1, hcls: "colh--quiet colh--num", ccls: "brow__q num", can: btNever, sort: () => null,
      cell: (r) => (pkStr(r.min_quality) ? r.min_quality + "+" : null) },
    { key: "time", head: "Time", dir: 1, hcls: "colh--num", ccls: "brow__time num", sort: (r) => (num(r.value_time) ? r.value_time : null),
      cell: (r) => pkStr(r.time) },
    { key: "from", head: "From", dir: -1, hcls: "", ccls: "brow__from", extra: (r) => (btNone(r) ? "brow__from--none" : ""),
      sort: (r) => (num(r.from_n) ? r.from_n : null), cell: (r) => pkStr(r.from) },
  ];
  function btOpen(rows, ctx) {        // the rows ticked at the opening first, then every row by name, A to Z (ties by key)
    const first = ctx.first || new Set();
    const by = (a, b) => pkCmp(a.name, b.name) || pkCmp(a.key, b.key);
    return rows.filter((r) => first.has(r.key)).sort(by).concat(rows.filter((r) => !first.has(r.key)).sort(by));
  }
  const BLUEPRINT_TABLE = { columns: BLUEPRINT_COLUMNS, id: (r) => r.key, name: (r) => r.name, can: () => true,
                            open: btOpen, marked: () => "name", choice: () => null, rowCls: () => "brow", most: "Four" };
  function btKeep() {                 // the filters, the typed text read once: the kind, the name, "Has a contract family"
    const f = bt.f, q = f.q.trim().toLowerCase();
    return (r) => {
      if (f.kind === BT_OTHER ? BT_KINDS.includes(r.kind) : f.kind !== null && r.kind !== f.kind) return false;
      if (f.fam && btNone(r)) return false;
      return !q || r.name.toLowerCase().includes(q);
    };
  }
  function btKindsOf(rows) {          // the kinds offered: each of the four some row has, then Other when a row has none of them
    const has = new Set(rows.map((r) => r.kind));
    const out = BT_KINDS.filter((k) => has.has(k));
    if (rows.some((r) => !BT_KINDS.includes(r.kind))) out.push(BT_OTHER);
    return out;
  }
  function btTable() {
    const st = { sort: bt.sort, draft: bt.draft || [], refused: bt.refused, keep: btKeep() };
    return otabTable(BLUEPRINT_TABLE, bt.cat.rows, st, { first: bt.first }, btOn);
  }

  // ---- its home in the layer: the top (title, the catalog's line, the filters, the search, the count, the send, Back), heads, rows
  function btSendWords(n) {
    const bps = n === 1 ? "1 blueprint" : n + " blueprints";
    return bt.sending ? "Showing " + bps + "…" : n ? "Show " + bps : "Show blueprints";
  }
  function btLeftOut() {
    const n = bt.g ? bt.g.left_out : null;
    return Number.isInteger(n) && n > 0 ? String(n) : null;
  }
  function btTopKey() {
    return JSON.stringify([bt.cstate, bt.draft ? bt.draft.length : 0, !!bt.refused, bt.sending, btStored().length === 0, btMax(), btLeftOut()]);
  }
  function btFindBox() {              // the name search: one input an opening, moved into each top drawn
    if (!bt.find) {
      const inp = h("input", "");
      inp.type = "text";
      inp.placeholder = "Find by name";
      inp.setAttribute("aria-label", "Find a blueprint by name");
      inp.autocomplete = "off";
      inp.spellcheck = false;
      inp.value = bt.f.q;
      inp.addEventListener("input", () => { bt.f.q = inp.value; guarded("picker", btRows); });
      for (const k of ["keydown", "keypress", "keyup"]) inp.addEventListener(k, (e) => e.stopPropagation());
      bt.find = inp;
    }
    return h("label", "find__box otab__find", icon("find"), bt.find);
  }
  function btTop(inView) {            // inView: the home in Crafting's place, with no Back
    const held = bt.cstate === "held" && bt.cat.rows.length > 0;
    const title = h("div", "otab__title", h("h1", "act__kind", icon("doc"), "Blueprints"));
    const top = h("div", "otab__top", title);
    const back = pkButton("pbtn--quiet" + (held ? "" : " pbtn--sm"), "x", "Back", (e) => { if (e.detail < 2) btBack(); });
    if (!held) { if (!inView) title.appendChild(back); return top; }
    if (bt.cat.blueprints_text) title.appendChild(h("p", "otab__place", h("span", "otab__src", bt.cat.blueprints_text)));
    const radio = (v) => {
      const inp = h("input", "");
      inp.type = "radio";
      inp.name = "b-kind";
      inp.checked = bt.f.kind === v;
      inp.addEventListener("change", () => { if (inp.checked) btFilter("kind", v); });
      const b = h("label", "seg__b", inp, v === null ? "All" : v);
      if (v !== null) b.dataset.value = v;
      return b;
    };
    const kinds = h("div", "seg", [null].concat(btKindsOf(bt.cat.rows)).map(radio));
    kinds.setAttribute("role", "radiogroup");
    kinds.dataset.filter = "kind";
    const famIn = h("input", "");
    famIn.type = "checkbox";
    famIn.checked = bt.f.fam;
    famIn.addEventListener("change", () => btFilter("fam", famIn.checked));
    const famB = h("label", "seg__b", famIn, "Has a contract family");
    famB.dataset.value = "fam";
    const fam = h("div", "seg", famB);
    fam.dataset.filter = "fam";
    const n = bt.draft ? bt.draft.length : 0;
    const send = pkButton("otab__send", "check", btSendWords(n), (e) => btSend(e.currentTarget, e));
    send.disabled = n === 0 || bt.sending;
    const brk = h("span", "otab__brk");
    brk.setAttribute("aria-hidden", "true");
    top.appendChild(h("div", "otab__bar", kinds, brk, btFindBox(), fam, inView ? null : back,
                      h("p", "otab__count" + (bt.refused ? " otab__count--full" : ""), h("b", "num", String(n)), " of " + btMax() + " picked"),
                      send));
    const left = btLeftOut();
    if (left) top.appendChild(h("p", "otab__left", icon("dot"), h("span", "", BT_LEFT_OUT + ":"), h("span", "num", left)));
    if (!btStored().length && !n) {
      top.appendChild(h("p", "otab__first", "Tick up to four blueprints to see them as cards on Crafting: what each takes, where its ore is found, and where it comes from."));
    }
    return top;
  }
  const btOn = {
    tick(id, name, e) {
      if (notTaken(e, bt.rowsAt) || !bt.draft) return;
      const i = bt.draft.findIndex((d) => d.id === id);
      if (i >= 0) { bt.draft.splice(i, 1); bt.refused = null; }
      else if (bt.draft.length >= btMax()) bt.refused = id;     // refused in place; the draft keeps its four
      else { bt.draft.push({ id: id, q: null }); bt.refused = null; }
      bt.touched = true;
      btDraw();
    },
    quality() {},                     // a blueprint has no choice of its own
    sort(c, e) {
      if (notTaken(e, bt.rowsAt)) return;
      bt.sort = bt.sort && bt.sort.key === c.key ? { key: c.key, dir: -bt.sort.dir } : { key: c.key, dir: c.dir };
      bt.scrollReset = true;
      btDraw();
    },
  };
  function btFilter(name, v) {
    bt.f[name] = v;
    bt.scrollReset = true;
    btDraw();
  }
  function btDraw() { bt.gen++; pkRefresh(); }
  /* A draw that may take the search box out of the page and put it back: its focus and its caret are given back. */
  function btKeepFind(draw) {
    const inp = bt.find, had = !!inp && document.activeElement === inp;
    const s = had ? inp.selectionStart : 0, e = had ? inp.selectionEnd : 0, d = had ? inp.selectionDirection : "none";
    draw();
    if (had && inp.isConnected && document.activeElement !== inp) {
      inp.focus({ preventScroll: true });
      inp.setSelectionRange(s, e, d);
    }
  }
  /* A letter typed: the heads and the rows drawn again under the box, the top and the box left in place; the rows'
     scroll at the top. */
  function btRows() {
    const hm = bt.home;
    bt.scrollReset = true;
    if (!hm || !hm.root.isConnected || !hm.tb || hm.gen !== bt.gen) { btDraw(); return; }
    const tb = btTable();
    hm.tb.heads.replaceWith(tb.heads);
    hm.tb.rows.replaceWith(tb.rows);
    hm.tb = tb;
    bt.scrollReset = false;
    bt.rowsAt = Date.now();
  }
  function btHome(root) {
    const old = bt.home;
    if (old && old.root === root && old.gen === bt.gen && root.firstChild) {
      const key = btTopKey();         // a message: the top alone, when what it shows changed
      if (key !== old.topKey) btKeepFind(() => { const top = btTop(root === bt.viewRoot); old.top.replaceWith(top); old.top = top; old.topKey = key; });
      return;
    }
    const keep = old && old.root === root && old.tb && !bt.scrollReset ? old.tb.rows.scrollTop : 0;
    btKeepFind(() => {
      root.textContent = "";
      const hm = { root: root, gen: bt.gen, top: btTop(root === bt.viewRoot), topKey: btTopKey(), tb: null };
      bt.home = hm;
      root.appendChild(hm.top);
      bt.scrollReset = false;
      if (bt.cstate !== "held") { root.appendChild(otabState(bt, "blueprint table", btLoad)); return; }
      const tb = btTable();
      if (!bt.cat.rows.length) { root.append(tb.heads); return; }   // a catalog with no rows: the heads alone
      hm.tb = tb;
      root.append(tb.heads, tb.rows);
      tb.rows.scrollTop = keep;
      bt.rowsAt = Date.now();
    });
  }

  // ---- opening, closing, the send
  /* The one way in: the layer over the view region, every filter on all, an empty search box, the ticked rows first. */
  function btOpenTable() {
    if (!bt.g) return;
    if (!bt.draft) { bt.draft = btStored(); bt.touched = false; }
    bt.first = new Set(bt.draft.map((d) => d.id));
    bt.f = { kind: null, q: "", fam: false };
    bt.find = null;
    bt.refused = null;
    bt.scrollReset = true;
    pk.layer = "blueprints";
    btDraw();
  }
  function btFromPanel(e) {           // the desk panel's "Blueprint table"
    if (e && e.detail > 1) return;
    closePanel();
    if (btInView()) return;           // the table already stands in Crafting's place
    btOpenTable();
  }
  function btBack() {                 // Back: the draft is dropped; the sort stays
    bt.draft = null;
    bt.touched = false;
    bt.refused = null;
    pk.layer = null;
    btDraw();
  }
  function btSentShown() {            // a message newer than the send carries the list sent
    return !!(bt.sent && bt.g && pk.msgs > bt.sentMsg && pkSame(btStored(), bt.sent));
  }
  function btSentArrived() {
    bt.sent = null;
    bt.sending = false;
    clearTimeout(bt.sendTimer);
    bt.draft = null;
    bt.touched = false;
    bt.refused = null;
    if (pk.layer === "blueprints") pk.layer = null;
    bt.gen++;
  }
  async function btSend(btn, e) {
    if (!bt.draft || !bt.draft.length || bt.sending || busy || (e && e.detail > 1)) return;
    const list = bt.draft.map((d) => ({ id: d.id, q: null }));
    bt.sent = list;
    bt.sentMsg = pk.msgs;
    bt.sending = true;
    btn.lastChild.textContent = btSendWords(list.length);
    let took = false;
    await change("/api/picks/group", { group: "crafts", items: list.map((d) => ({ key: d.id })) }, btn, "The pick list", () => { took = true; }, e);
    if (!took) {                       // refused, or no answer: the draft stays as it was
      bt.sent = null;
      bt.sending = false;
      btn.lastChild.textContent = btSendWords(bt.draft ? bt.draft.length : 0);
    } else if (btSentShown()) {
      btSentArrived();                 // the message came before the answer
    } else {
      clearTimeout(bt.sendTimer);
      bt.sendTimer = setTimeout(() => { bt.sending = false; guarded("picker", pkRefresh); }, CHANGE_HOLD_MS);
    }
    guarded("picker", pkRefresh);
  }
  /* "Picked"'s BLUEPRINTS group (the goods group's shape): one line of the picked
     blueprints' `name`s joined by ", " (on up to two lines, whole in its title), the group's `text` ("Picked 4:12 PM")
     and the left-out line (the table's fixed caption with `left_out` as its figure, only above 0) in the pin row's muted
     `.ppick__when`, then "Blueprint table" and "Clear" (the group's whole list sent as `[]`, through change()). Empty:
     "Nothing picked" and "Blueprint table" alone; Clear stays while `left_out` counts stored picks the table lacks. Drawn
     exactly when `picks.crafts` is an object (`bt.g`). */
  function blueprintsGroup() {
    const items = (Array.isArray(bt.g.items) ? bt.g.items : []).filter((x) => pkObj(x) && pkStr(x.key));
    const left = btLeftOut();
    const open = pkButton("pbtn--sm", "find", "Blueprint table", btFromPanel);
    const clear = items.length || left
      ? pkButton("pbtn--sm pbtn--quiet", "x", "Clear", (e) => change("/api/picks/group", { group: "crafts", items: [] }, e.currentTarget, "The pick list", null, e))
      : null;
    const g = h("div", "ppick__grp", h("dt", "cap", "Blueprints"),
                h("dd", "", items.length ? t("span", "ppick__bps", items.map((x) => pkStr(x.name)).filter(Boolean).join(", "), 2)
                                         : h("span", "ppick__none", "Nothing picked"),
                  pkStr(bt.g.text) ? h("span", "ppick__when", bt.g.text) : null,
                  left ? h("span", "ppick__when", BT_LEFT_OUT + ": ", h("span", "num", left)) : null,
                  h("div", "ppick__acts", open, clear)));
    g.dataset.group = "blueprints";
    return g;
  }

  // ---------------------------------------------------------------- the status pages: Ship, Me, Game
  /* Plan T1049 section 7, stage EP1; the look is the design's (T1050). A page is its head, a note when the model
     has one, and one block holding every section (`views.ship_status` and its two siblings make the model; STATE.md,
     "The status pages"). A section is a pane with its title in a gutter and its cells beside it, in one of two sizes:
     big (label over value) for SX_BIG, a row (label left, value right) for the rest.

     **Nodes once, values live.** The block's data is the page's shape (sxShape: keys, titles, tiers, the cells' kinds
     and labels), so a message that changes values only finds the same nodes: each cell's `put` writes texts (through
     the one text node it was built with), classes and a meter's fill. A new shape builds the block again.
     **No value moves a height**: a figure's line keeps its step's height when its type steps down (sxFigures), a
     meter with nothing to show keeps its place, and the rows are of one height; so the fit, which runs at every
     message, always lands on the same step and drops the same sections.
     **The fit**: the block has two type steps under its own size (SX_STEPS, at the controls' level), then the sections
     go by tier, the last of the page first (`data-cut`: the tier, and the place in the page as its fraction, since in
     landscape the columns part the page's order). A tier 3 section does not come back while a tier 2 one stays
     dropped (fresh()), and a tier 1 section never goes. The foot line says what is not shown.
     The free space of the live views draws the same sections: sxPage([section], { step: "m" }) and its `put`. */
  const SX_STEPS = "m s";              // the stylesheet's `.sx-page[data-step]` rules; its own size is l
  const SX_BIG = new Set(["flight", "doors", "vitals", "surroundings", "client"]);
  const SX_KINDS = new Set(["figure", "gauge", "lamp", "text", "weapon"]);
  const SX_MAX = Object.freeze({ sections: 12, cells: 40, lamps: 3 });     // drawn at most: a model holds 8 sections, 14 cells
  const SX_TONE = { warn: " sc--warn", bad: " sc--bad" };
  const SX_LAMP = { on: "on", off: "off" };                                // any other state is not known
  const sxStr = (x) => (typeof x === "string" ? x : num(x) ? String(x) : null);
  const sxName = (x) => (typeof x === "string" && /^[a-z0-9_]{1,24}$/.test(x) ? x : "other");     // a key as a class

  function sxCells(s) {                // a section's cells the page knows how to draw, in order
    return (Array.isArray(s.cells) ? s.cells : []).filter((c) => roObj(c) && SX_KINDS.has(c.kind)).slice(0, SX_MAX.cells);
  }
  function sxSections(status) {
    return (Array.isArray(status.sections) ? status.sections : []).filter((s) => roObj(s) && sxCells(s).length).slice(0, SX_MAX.sections);
  }
  function sxLamps(c) {
    return (Array.isArray(c.lamps) ? c.lamps : []).filter(roObj).slice(0, SX_MAX.lamps);
  }
  function sxShape(s) {
    return { key: sxName(s.key), title: sxStr(s.title) || "", tier: s.tier === 1 || s.tier === 2 ? s.tier : 3,
             cells: sxCells(s).map((c) => ({ k: sxName(c.k), kind: c.kind, label: sxStr(c.label) || "",
                                             lamps: c.kind === "weapon" ? sxLamps(c).map((x) => sxStr(x.label) || "") : undefined })) };
  }
  // an element with one text node, and its text: written in place, so no node comes or goes
  function sxT(tag, cls, text) {
    const n = h(tag, cls);
    n.appendChild(document.createTextNode(text || ""));
    return n;
  }
  function sxPut(n, text, tip) {
    const s = text === null ? "" : text;
    if (n.lastChild.data !== s) n.lastChild.data = s;
    if (tip && n.title !== s) n.title = s;
  }
  // the two marks of a tone, its triangle and its octagon (PG-1): the cell's tone class shows its own
  const sxMarks = () => [icon("warn", "sc__warn"), icon("stop", "sc__bad")];

  /* One cell: { node, put(c) }. A lamp's state is told by its square first (on filled, off empty,
     not known dashed), then by the label's shade, then by the word. */
  function sxCell(shape, big) {
    const base = "sc sc--" + shape.kind + " sc--f-" + shape.k;
    const key = sxT("span", "sc__k", shape.label);
    key.title = shape.label;
    if (shape.kind === "weapon") {
      const lamps = shape.lamps.map(() => ({ sq: h("span", "sq"), q: h("span", "wp__q", "?") }));
      const name = sxT("span", "wp__n", shape.label);
      name.title = shape.label;        // the game's own names run past the column: an ellipsis, the whole in the title
      return { node: h("div", base + " wp", name, lamps.map((x) => h("span", "wp__l", x.sq, x.q))), put: (c) => {
        const got = sxLamps(c);
        lamps.forEach((x, i) => {
          const s = SX_LAMP[got[i] && got[i].state] || "q";
          setClass(x.sq, "sq sq--" + s);
          show(x.sq, s !== "q");
          show(x.q, s === "q");
        });
      } };
    }
    const word = sxT("span", "sc__w"), v = h("b", "sc__v");
    if (shape.kind === "lamp") {
      const sq = h("span", "sq"), mark = [sxMarks(), sq];
      v.append(word);
      if (big) v.prepend(...mark.flat());
      return { node: big ? h("div", base, key, v) : h("div", base, mark, key, v), put: (c, node) => {
        const s = SX_LAMP[c.state] || "q";
        setClass(sq, "sq sq--" + s);
        setClass(node, base + " sc--" + s + (SX_TONE[c.tone] || ""));
        sxPut(word, s === "q" ? "?" : sxStr(c.text) || "?");
      } };
    }
    const unit = sxT("span", "sc__u"), of = sxT("span", "sc__of"), mark = sxT("span", "sc__t");
    const text = shape.kind === "text", bar = shape.kind === "gauge" ? meter(0, "meter--live") : null;
    const m = text ? null : h("span", "sc__m", sxMarks(), mark);
    if (text && big) v.append(...sxMarks());
    v.append(word);
    if (!text) v.append(unit, of);
    const node = h("div", base, key, text && !big ? sxMarks() : m, v, bar);
    return { node: node, put: (c) => {
      const full = sxStr(c.text), tone = SX_TONE[c.tone] || "", says = text ? null : sxStr(c.mark);
      // what follows the first space of a number is its unit, drawn smaller; a text that is no number is never split
      const cut = big && !text && full !== null && /^[-+\u2212\d]/.test(full) ? full.indexOf(" ") : -1;
      setClass(node, base + (full === null ? " sc--q" : "") + tone);
      sxPut(word, full === null ? "?" : cut < 0 ? full : full.slice(0, cut), text);
      if (text) return;
      sxPut(unit, cut < 0 ? "" : full.slice(cut + 1));
      sxPut(of, full === null ? "" : sxStr(c.of));
      sxPut(mark, says);
      show(unit, cut >= 0);
      show(of, full !== null && !!sxStr(c.of));
      show(mark, !!says);
      show(m, !!says || !!tone);
      if (!bar) return;
      const fill = String(num(c.fill) ? Math.max(0, Math.min(1, c.fill)) : 0);
      if (bar.style.getPropertyValue("--v") !== fill) bar.style.setProperty("--v", fill);
      bar.classList.toggle("is-none", full === null || !num(c.fill));
    } };
  }

  /* One section: { node, put(section) }, `at` its place in the page. */
  function sxSection(shape, at) {
    const big = SX_BIG.has(shape.key), cells = shape.cells.map((c) => sxCell(c, big));
    const g = h("div", "sx__g"), guns = shape.cells.filter((c) => c.kind === "weapon");
    let heads = Math.min(2, guns.length);               // the weapons stand two a line: a head for each half
    cells.forEach((c, i) => {
      if (shape.cells[i].kind === "weapon") {
        for (; heads > 0; heads--) g.appendChild(h("div", "wp wp--h", h("span"), guns[0].lamps.map((x) => h("span", "", x))));
      }
      g.appendChild(c.node);
    });
    const more = sxT("span", "sx__more");
    const n = h("section", "sx frame sx--" + shape.key + (big ? " sx--big" : " sx--row"), h("h2", "sx__t", shape.title, more), g);
    n.dataset.sx = shape.title;
    n.dataset.n = String(shape.cells.length);
    n.dataset.at = String(at);
    n.style.order = String(at);
    if (shape.tier === 2) cut(n, 2 + at / 100);
    else if (shape.tier === 3) fresh(n, 3 + at / 100);
    return { node: n, put: (s) => {
      sxCells(s).forEach((c, i) => cells[i].put(c, cells[i].node));
      const k = num(s.more) && s.more > 0 ? Math.floor(s.more) : 0;
      sxPut(more, k ? "+" + k + " more" : "");
      show(more, !!k);
    } };
  }

  /* The sections of `shapes` in one block: { node, put(sections, stale) }, `sections` of the very shapes it was
     built from. `o.right`: the keys that stand in the right column where the view is wide enough for two. `o.step`:
     a step the block is drawn at and keeps; without one the fit takes its steps. */
  function sxPage(shapes, o) {
    const a = h("div", "sx-col"), b = h("div", "sx-col"), right = new Set((o && o.right) || []);
    const list = shapes.map((s, i) => sxSection(s, i));
    list.forEach((s, i) => (right.has(shapes[i].key) ? b : a).appendChild(s.node));
    const has = (k) => shapes.some((s) => s.key === k);
    const base = "sx-page" + (has("doors") && has("ship") ? " sx-page--pair" : "");
    const foot = sxT("p", "sx-foot");
    foot.hidden = true;
    const n = h("div", base, a, b, foot);
    if (o && o.step) n.dataset.step = o.step;
    else {
      n.dataset.shrink = String(CTL_SHRINK);
      n.dataset.steps = SX_STEPS;
    }
    return { node: n, put: (sections, stale) => {
      n.classList.toggle("is-old", stale === true);
      sections.forEach((s, i) => { if (list[i]) list[i].put(s); });
    } };
  }
  /* "+26 more: Assists, Settings": the cells of the sections the fit dropped, then their titles in the page's order. */
  function sxFoot() {
    for (const f of ui.host.querySelectorAll(".sx-foot")) {
      const gone = Array.from(f.parentNode.querySelectorAll("[data-sx].is-cut")).sort((x, y) => x.dataset.at - y.dataset.at);
      sxPut(f, gone.length ? "+" + gone.reduce((k, x) => k + +x.dataset.n, 0) + " more: " + gone.map((x) => x.dataset.sx).join(", ") : "");
      show(f, gone.length > 0);
    }
  }
  /* A big figure too long for its cell steps down twice, to --t-xl and then --t-l; past that it ends in an ellipsis
     (a text of no shape the game sends). Measured at the block's own step, so it runs after the fit's pass has chosen
     it; the line keeps its height and the cell clips its own width, so nothing it does can change that choice.
     `root`: the view, or one section of it. */
  function sxFigures(root) {
    const all = Array.from(root.querySelectorAll(".sx--big :is(.sc--figure, .sc--gauge) > .sc__v")).filter((v) => v.offsetParent);
    const past = (v) => {
      const k = drawnScale(), end = v.getBoundingClientRect().right / k + 0.5;
      return Array.from(v.children).some((x) => x.getBoundingClientRect().right / k > end);
    };
    for (const v of all) v.classList.remove("is-long", "is-longer");
    const long = all.filter(past);
    for (const v of long) v.classList.add("is-long");
    for (const v of long.filter(past)) v.classList.add("is-longer");
  }

  let sxNow = null;                    // the newest model of the page drawn: { status, sections }, what the live writers read
  function sxView(name, status, right) {
    const sections = sxSections(status), shapes = sections.map(sxShape);
    sxNow = { status: status, sections: sections };
    return [
      B("head", "sx-head", { name: name }, (d, live) => {
        const title = sxT("p", "act__where"), sub = sxT("p", "sx-head__sub");
        const old = h("p", "stale-key", icon("warn"), "No new readings");
        live.push(() => {
          const s = sxNow.status;
          sxPut(title, sxStr(s.title), true);
          show(title, !!sxStr(s.title));
          sxPut(sub, sxStr(s.sub), true);
          show(sub, !!sxStr(s.sub));
          show(old, s.stale === true);
        });
        return h("header", "", h("div", "act__head", h("h1", "act__kind", icon(VIEW_ICON[d.name] || "dot"), VIEW_LABEL[d.name] || d.name), title, old), sub);
      }),
      sxStr(status.note) ? B("note", "sx-note" + (shapes.length ? " sx-note--line" : ""), null, (d, live) => {
        const n = sxT("p", "");
        live.push(() => sxPut(n, sxStr(sxNow.status.note)));
        return n;
      }) : null,
      shapes.length ? B("status", "", { page: name, sections: shapes }, (d, live) => {
        const page = sxPage(d.sections, { right: right });
        live.push(() => page.put(sxNow.sections, sxNow.status.stale));
        return page.node;
      }) : null,
    ];
  }
  /* The ship you sit in, from the game's telemetry: flight, doors, power, warning lamps, assists, weapons, settings. */
  function vShip(m) {
    if (!roObj(m.status)) return frameOnly("ship");
    const right = ["power", "lamps", "assists", "settings"];      // the weapons stay under Flight, in the page's other column
    return sxView("ship", m.status, right);
  }
  /* You: vitals, what is around you, and the seat. */
  function vMe(m) {
    if (!roObj(m.status)) return frameOnly("me");
    const right = ["surroundings", "seat"];                       // beside the vitals, the page's figures
    return sxView("me", m.status, right);
  }
  /* The game itself: this PC's frame and memory, the network, its server and the stream the readings come from. */
  function vGame(m) {
    if (!roObj(m.status)) return frameOnly("game");
    const right = ["network", "server", "stream"];                // beside this PC's own figures
    return sxView("game", m.status, right);
  }

  // ---------------------------------------------------------------- the contract tracker (stage TR2)
  /* The Contracts view (DECISIONS VW-19, VW-20; rulings
     U73 to U81). The model is views.contracts_view's (STATE.md, "`contracts`"): every word, figure and
     time is the model's; the page places them and adds only the design's fixed captions. The leading
     contract is held[0] (U73), one card; every other held contract is a row of one pane. Strong words
     come from keys, never from a word (U80): `brief.law` while `brief.unlawful` is true, `brief.group`
     whenever set, an ended row's end word colored by its `tone`. What gives way, highest first: the
     history 9; ended rows 8.5, then the ended group 8; carried rows 7.6, then the carried group 7.5
     (none while one of its rows is pinned); the rows' short brief 7 and meta line 6 (each one kind of
     line); the card's payout parts 5, site 4.8, brief 4.6, place 4.4; last of all held rows after the
     first at 1, the last first, counted in "+N more held". A group's first row has no level of its own
     and leaves only with its group (U79). */
  const TRK_JOIN = " · ";
  const trkStr = (x) => (typeof x === "string" && x ? x : null);
  /* When a block of the view was last built: what was under the pointer may have moved then, so the Pin and
     Dismiss buttons take a click as every other list with row buttons does, through notTaken() (review T453,
     finding 4). Each of the view's builders passes its node through trkDrawn(). */
  let trkAt = 0;
  function trkDrawn(n) {
    trkAt = Date.now();
    return n;
  }
  // VW-20, U81: a row's short brief, or the card's seven parts; `site`: with the site's indoors or open word after the shape (T1076)
  function trkBrief(tag, cls, b, short, site) {
    if (!b || typeof b !== "object") return null;
    const keys = short ? ["law", "shape", trkStr(b.group) ? "group" : "solo"]
                       : ["law", "shape", "solo", "group", "risk", "needs", "marks"];
    const parts = [];
    for (const k of keys) {
      const w = trkStr(b[k]);
      if (!w) continue;
      if (parts.length) parts.push(TRK_JOIN);
      parts.push((k === "law" && b.unlawful === true) || k === "group" ? h("b", "", w) : w);
    }
    if (parts.length && site && cbObj(b.site) && trkStr(b.site.where)) {
      const at = [b.law, b.shape].filter(trkStr).length;   // after them, so that the one line never cuts it first
      const w = b.site.where === "?" ? "Site: ?" : b.site.where;
      if (at) parts.splice(2 * at - 1, 0, TRK_JOIN, w); else parts.unshift(w, TRK_JOIN);
    }
    if (!parts.length) return null;
    const n = h(tag, cls, parts);
    n.title = n.textContent;
    return n;
  }
  function trkMore(base, word) {            // the built "+N more" line in the design's wording
    const n = moreLine("p", "trk__more", "below", base);
    n.dataset.word = word;
    writeMoreOne(n);
    return n;
  }
  function trkPin(c) {                      // a held contract's pin control: one change through change()
    // `pinnable` false: a contract the pin route can never take (held without a mission id, T453): no Pin at all
    // (U70); `can_pin` alone decides the busy mark
    if (c.pinnable === false) return null;
    const on = c.pinned === true;
    const b = h("button", "pbtn pbtn--sm trk__pin" + (on ? "" : " pbtn--quiet"), icon(on ? "x" : "pin"), on ? "Unpin" : "Pin");
    b.type = "button";
    b.setAttribute("aria-pressed", String(on));
    if (on) b.title = "Unpin";
    if (c.can_pin !== true) { b.disabled = true; b.setAttribute("aria-busy", "true"); }  // catching up: the busy mark
    b.addEventListener("click", (e) => {
      if (notTaken(e, trkAt)) return;
      change("/api/picks/pin", { mission: on ? null : c.id }, b, "The pin", null, e);
    });
    return b;
  }
  function trkLead(c) {                     // VW-19: held[0], the one card
    const kind = [trkStr(c.kind_name), trkStr(c.setting)].filter(Boolean).join(TRK_JOIN);
    const pay = c.payout && trkStr(c.payout.pay);
    const o = c.objective && trkStr(c.objective.text) ? c.objective : null;
    const acc = c.accepted && trkStr(c.accepted.text);
    const counts = [o && trkStr(o.count), c.progress && trkStr(c.progress.text), c.time && trkStr(c.time.text)].filter(Boolean);
    const where = c.where && trkStr(c.where.text);
    const po = c.payout || {};
    const payParts = [["Reputation", po.rep], ["Blueprints", po.blueprints], ["Partial pay", po.partial],
                      ["Taken at", c.brief ? c.brief.taken : null]].filter((x) => trkStr(x[1]));   // a guild hall's board (T1076)
    const brief = trkBrief("p", "trk__brief clamp2", c.brief, false);
    const site = c.brief && c.brief.site && typeof c.brief.site === "object" ? c.brief.site : null;
    const siteWords = site ? [site.where, site.own, site.candidates].map(trkStr).filter(Boolean).join(TRK_JOIN) : "";
    const card = h("article", "contract trk__lead",
      h("div", "trk__marks", h("span", "obj__n", two(c.n)),
        c.leads === true ? h("span", "trk__tag", "Leading") : null,
        c.pinned === true ? h("span", "trk__tag", icon("pin"), "Pinned") : null,
        acc ? h("span", "asof trk__acc", acc) : h("span", "trk__acc"),
        trkPin(c)),
      h("header", "contract__head",
        h("p", "contract__giver", h("span", "contract__from", "From"), t("b", "", c.giver || "Unknown giver")),
        kind ? t("span", "contract__kind", kind) : null,
        h("p", "contract__pay num", pay || "?")),
      t("h2", "contract__title", c.title, 2),
      // U76: the model's line for no open objective, muted and never a lead; neither key: nothing
      // the objective's number, the model's `obj_n` (T456); "•" while the model has none, as the design draws it
      o ? h("ol", "objs", h("li", "obj obj--now", h("span", "obj__n", num(o.obj_n) && o.obj_n > 0 ? two(o.obj_n) : "•"),
                            lead("span", "obj__t", o.text, "sentence", 2)))
        : trkStr(c.no_objective) ? h("p", "obj--none", c.no_objective) : null,
      counts.length ? h("p", "contract__count", counts.map((x) => h("span", "", x))) : null,
      where ? cut(h("p", "trk__where", icon("pin"), t("span", "", where)), 4.4) : null,
      payParts.length ? cut(h("dl", "trk__pay", payParts.map((x) => [h("dt", "cap", x[0]), t("dd", "", x[1], 2)])), 5) : null,
      brief ? cut(brief, 4.6) : null,
      siteWords ? cut(h("p", "trk__site clamp2", h("span", "cap", "Site"), siteWords), 4.8) : null);
    return card;
  }
  function trkRow(c, drop) {                // VW-19: a held contract after the first, one row; counted at 1 (U73)
    const o = c.objective && trkStr(c.objective.text) ? c.objective : null;
    const meta = [trkStr(c.kind_name), trkStr(c.setting), trkStr(c.giver) ? "From " + c.giver : null,
                  c.accepted && trkStr(c.accepted.text), c.time && trkStr(c.time.text)].filter(Boolean).join(TRK_JOIN);
    const metaN = meta ? cut(t("p", "trk-trow__meta", meta), 6) : null;
    if (metaN) metaN.dataset.group = "rmeta";
    const brief = trkBrief("p", "trk-trow__brief clamp1", c.brief, true);
    if (brief) { cut(brief, 7); brief.dataset.group = "rbrief"; }
    const pay = c.payout && trkStr(c.payout.pay);
    const done = c.progress && trkStr(c.progress.text);
    return countRow(h("li", "trk-trow", h("span", "obj__n trk-trow__n", two(c.n)),
      h("div", "trk-trow__main", t("p", "trk-trow__title", c.title),
        o ? t("p", "trk-trow__obj", o.text)
          : trkStr(c.no_objective) ? h("p", "trk-trow__obj trk-trow__obj--none", c.no_objective) : null,
        metaN, brief),
      h("div", "trk-trow__side", h("b", "trk-trow__pay num", pay || "?"), done ? h("span", "asof trk-trow__done", done) : null),
      trkPin(c)), 1, "", drop);
  }
  /* The carried group (`live`: Dismiss on each row, "waiting" from picks.pin.waiting, U74) or the group
     of `last` (no game running: no Dismiss, a pinned row "Pinned" and no more). */
  function trkGroup(g, live, capText, waiting) {
    const rows = (Array.isArray(g.rows) ? g.rows : []).filter((r) => r && typeof r === "object");
    if (!rows.length) return null;
    const ul = h("ul", "trk-crows", rows.map((r, i) => {
      const meta = [trkStr(r.giver), trkStr(r.kind_name), trkStr(r.progress)].filter(Boolean).join(TRK_JOIN);
      const tag = r.pinned === true ? h("span", "trk__tag", icon("pin"), live && waiting ? "Pinned · waiting" : "Pinned") : null;
      let btn = null;
      if (live) {
        btn = h("button", "pbtn pbtn--sm pbtn--quiet", icon("x"), "Dismiss");
        btn.type = "button";
        btn.addEventListener("click", (e) => {
          if (notTaken(e, trkAt)) return;
          change("/api/contracts/dismiss", { mission: r.id }, btn, "The contract", null, e);
        });
      }
      const li = h("li", "trk-crow", h("div", "trk-crow__main", t("p", "trk-crow__title", r.title),
        meta ? t("p", "trk-crow__meta", meta) : null), tag, btn);
      return i === 0 || r.pinned === true ? li : countRow(li, 7.6, "", rows.length - 1 - i);   // U79: the first row goes with its group
    }));
    const sec = h("section", "trk__carried frame", cap(capText), trkStr(g.text) ? t("p", "trk__sub", g.text, 2) : null, ul, trkMore(g.more, ""));
    return rows.some((r) => r.pinned === true) ? sec : cut(sec, 7.5);
  }
  function trkEnded(g) {
    const rows = (Array.isArray(g.rows) ? g.rows : []).filter((r) => r && typeof r === "object");
    if (!rows.length) return null;
    const ul = h("ul", "trk-erows", rows.map((r, i) => {
      const li = h("li", "trk-erow", t("span", "trk-erow__title", r.title), t("span", "trk-erow__giver", r.giver || ""),
        h("span", "trk-erow__end" + (r.tone === "ok" ? " trk-erow__end--ok" : r.tone === "bad" ? " trk-erow__end--bad" : ""), trkStr(r.end) || ""),
        h("span", "trk-erow__t num", trkStr(r.text) || ""), h("span", "trk-erow__pay num", trkStr(r.pay) || ""));
      return i === 0 ? li : countRow(li, 8.5, "", rows.length - 1 - i);
    }));
    return cut(h("section", "trk__ended", cap("Ended this session"), ul, trkMore(g.more, "")), 8);
  }
  function trkHistory(g) {
    if (!trkStr(g.text)) return null;
    const gv = (Array.isArray(g.by_giver) ? g.by_giver : []).filter((x) => x && trkStr(x.giver))
      .map((x) => x.giver + (num(x.done) ? " " + x.done : "")).join(TRK_JOIN);
    return cut(h("section", "trk__hist", cap("History"), t("p", "", g.text, 2), gv ? t("p", "trk__givers", gv, 2) : null,
                 trkStr(g.pay) ? t("p", "", g.pay) : null), 9);
  }
  function vContracts(m, b) {
    const hd = m.head && typeof m.head === "object" ? m.head : {};
    const p = picksOf(b), pin = p && p.pin && typeof p.pin === "object" ? p.pin : null;
    const out = [B("head", "trk__head", { text: hd.text, kinds: hd.kinds, est: m.est_from }, (d) => trkDrawn(h("header", "",
      h("h1", "act__kind", icon("flag"), VIEW_LABEL.contracts),
      lead("p", "trk__count", trkStr(d.text) || "", "name", 1),          // a main word (PG-15)
      trkStr(d.kinds) ? t("p", "trk__kinds", d.kinds) : null,
      trkStr(d.est) ? h("span", "asof trk__src", "est.: " + d.est) : null)))];
    if (trkStr(m.note)) out.push(B("note", "trk__note", m.note, (d) => trkDrawn(h("p", "", icon("warn"), h("span", "", d)))));
    const held = (Array.isArray(m.held) ? m.held : []).filter((x) => x && typeof x === "object");
    const data = { held: held, more: m.more_held, carried: m.carried, last: m.last, ended: m.ended, history: m.history,
                   waiting: !!(pin && pin.waiting === true), ways: ctWay(b) };
    out.push(B("cols", "trk__cols", data, (d) => {
      const rest = d.held.slice(1);
      const list = rest.length ? h("section", "trk__list frame",
        h("ol", "trk-trows", rest.map((c, i) => trkRow(c, rest.length - 1 - i))), trkMore(d.more, "held")) : null;
      const carried = d.carried && typeof d.carried === "object" ? trkGroup(d.carried, true, "Carried over", d.waiting) : null;
      const last = d.last && typeof d.last === "object" ? trkGroup(d.last, false, "As the last session ended", false) : null;
      const ended = d.ended && typeof d.ended === "object" ? trkEnded(d.ended) : null;
      const hist = d.history && typeof d.history === "object" ? trkHistory(d.history) : null;
      // the empty tracker's way to the contract table (stage CB2 part B2): the view filter on all
      const empty = !d.held.length && !carried && !last && !ended
        ? h("div", "trk__empty frame", h("p", "trk__sub", "Nothing held and nothing carried from the last session."),
            d.ways ? pkButton("", "find", "What I'm after", (e) => { if (e.detail < 2) ctOpenTable(null); }) : null) : null;
      return trkDrawn(h("div", "", h("div", "trk__col", d.held.length ? trkLead(d.held[0]) : null, empty),
                        h("div", "trk__col", list, carried, last, ended, hist)));
    }));
    return out;
  }

  const RENDERERS = {
    now: vNow, travel: vTravel, daylight: vDaylight, mining: vMining, salvage: vSalvage, combat: vCombat, cargo: vCargo,
    mission: vMission, contracts: vContracts, refinery: vRefinery, crafting: vCrafting, trade: vTrade,
    ship: vShip, me: vMe, game: vGame, selling: vSelling, preflight: vPreflight, idle: vIdle,
    reference: vReference,
  };

  // ---------------------------------------------------------------- the feed and the plan notice

  /* The feed's empty line. With no game log found (service.log_found false: before the game's first
     start, or a game whose log is not where the service looks) it says so: nothing else on the page
     would, and the feed would only say that nothing happened (T142, item 6). */
  const FEED_EMPTY = "No events yet";
  const FEED_NO_LOG = "No game log yet: the game makes one when it starts";
  const FEED_NO_LOG_RUNNING = "The game is running, but its log has not been found";
  function renderFeed(lines, svc) {
    const want = lines.filter((x) => SHOW_MINOR || x.level !== "minor").reverse();   // newest first
    const keep = new Set(want.map((x) => x.id));
    for (const [id, item] of feedItems) {
      if (!keep.has(id)) { item.li.remove(); feedItems.delete(id); }
    }
    let prev = null;
    for (const line of want) {
      let item = feedItems.get(line.id);
      if (!item) {
        const li = h("li", "ev");
        const time = h("time", "num");
        const text = h("span");
        li.append(time, icon("dot"), text);
        item = { li: li, rev: -1, time: time, text: text };
        feedItems.set(line.id, item);
      }
      if (item.rev !== line.rev) {
        item.rev = line.rev;
        const tone = line.level === "alert" ? " ev--bad" : OK_KINDS.has(line.kind) ? " ev--ok" : "";
        setClass(item.li, "ev" + tone);
        const ic = icon(line.level === "alert" ? "stop" : ICONS[line.kind] || "dot");
        item.li.replaceChild(ic, item.li.children[1]);
        setText(item.time, timeText(parseIso(line.t)));
        setText(item.text, line.text);
      }
      const at = prev ? prev.nextSibling : ui.feedList.firstChild;
      if (at !== item.li) ui.feedList.insertBefore(item.li, at);
      prev = item.li;
    }
    const noLog = !!svc && svc.log_found === false;
    setText(ui.feedEmpty, !noLog ? FEED_EMPTY : svc.game_running === true ? FEED_NO_LOG_RUNNING : FEED_NO_LOG);
    show(ui.feedEmpty, want.length === 0);
  }

  /* The plan note: drawn when the plan's notice is a text and the service does not say it is dismissed
     (`notice_shown` false); with a `notice_key` it has the x. Drawn anew (the x's guard starts again)
     when it goes from not drawn to drawn or its key changes; a message that leaves it as it is does not. */
  let noteAt = 0, noteKey = null, noteDrawn = false;
  function renderPlanNote(b) {
    const p = b && b.plan;
    const note = p && typeof p.notice === "string" && p.notice && p.notice_shown !== false ? p.notice : "";
    const key = note && typeof p.notice_key === "string" && p.notice_key ? p.notice_key : null;
    if (note && (!noteDrawn || key !== noteKey)) noteAt = Date.now();
    noteDrawn = !!note;
    noteKey = key;
    show(ui.planNote, !!note);
    if (note) {
      setText(ui.planNoteT, note);
      ui.planNote.title = note;
    }
    const x = ui.planNote.querySelector(".dismiss");
    if (noteKey && !x) ui.planNote.appendChild(dismissX("Dismiss: the plan's note", () => noteKey, "The note", () => noteAt));
    else if (!noteKey && x) x.remove();
  }

  // ---------------------------------------------------------------- the stats panel (T658 stage S3)

  /* The panel beside the feed: the frame rate, the PC's load, temperature, power and memory, and the
     graphics settings (the design is dashboard/data/design/stats/STATS.md, option B; the plan is T658's
     section 10). It shows while the message's `service.stats.on` is true, never in a replay; then the
     bottom row is split in two (.app[data-stats="on"], style.css "the bottom row and the stats panel").
     Its data is the stream's `stats` event (dashboard/STATE.md, "The stats event"), a side event the
     service sends about once a second; every number in it is worded by the service, and this code adds
     only the fixed labels and units.
     - The cells are made once and kept. An event writes only the texts, classes and `--v` values that
       changed; the graph's path is set only when the graph did. A `stats` event draws nothing else: no
       view block, no fit, and it is not proof of life for the lost connection (only `state` and
       `keepalive` are). The panel's size containment keeps what it draws from moving the row.
     - `–` is "known to be nothing" (the game is not running, the capture is off), `?` "should be known
       and is not"; neither takes a level. With no event for STATS_STALE_MS (checked on the one-second
       tick) every value is `?`, no level is drawn and the graph is empty, until the next event.
     - A level is drawn in its color alone, the numeral and its meter: the accent (the user's base color)
       at ok, amber at warn, red at bad; the service's level words are not shown (DECISIONS ST-17).
     - The line form (under the rig reference) puts the items at a level first, bad then warn, and counts
       the ones that wrapped out of sight as "+N": measured after a change, only in that form.
     - The game's server numbers (the event's `server`, 5.0 with its Debug Info option on; plan T1009 stage
       B6b, design T1012 D4): the line "Server" (its frame rate, ping and packet loss) before priority 2,
       in the settings line's row in the full form, and SRV and PING among the line form's items. Their
       cells are in the panel only while the events carry the key (stServer), so without it the panel is the
       one above; the service words `?` and `–` itself there, and stWrite reads them as no value. */
  const STATS_STALE_MS = 3500;         // no stats event for this long: every value "?"
  const STATS_LEVEL = { ok: "lv-ok", warn: "lv-warn", bad: "lv-bad" };   // a level -> its class (its color alone, ST-17)
  const STATS_STATES = new Set(["off", "capture_off", "starting", "capturing", "no_frames", "unavailable", "failed"]);
  const STATS_DASH_STATES = new Set(["off", "capture_off"]);              // the frame rate is "–" in these
  const STATS_GRAPH = { w: 590, h: 100 };                                 // the graph's own units (viewBox)
  const stp = { on: false, at: 0, stale: true, cells: null, lineKey: null, lineForm: false };

  function stObj(x) { return x && typeof x === "object" && !Array.isArray(x) ? x : null; }
  function stStr(x) { return typeof x === "string" && x ? x : null; }

  /* One value: the numeral (its text, "of" a total, the unit), a meter or none, and the word slot `w`,
     empty since Dec 12 (a level is its color alone, the user's word, DECISIONS ST-17): it is kept so
     the top cells keep their height (style.css ".st__t > .st__w"). */
  function stValue(cls, unit, withTotal, bar) {
    const c = { cls: cls, unit: unit, fill: null };
    c.v = h("span");
    c.of = h("span", "st__of");
    c.tot = withTotal ? h("span") : null;
    c.u = h("span", "st__u");
    c.num = h("b", "st__num", c.v, c.of, c.tot, c.u);
    c.meter = bar === "fill" ? meter(0) : bar === "track" ? h("i", "meter") : null;
    c.w = h("span", "st__w");
    return c;
  }
  function buildStats() {
    const NS = "http://www.w3.org/2000/svg";
    const line = (cls, y) => {         // the graph's top or base: a line across at y
      const n = document.createElementNS(NS, "line");
      n.setAttribute("class", cls);
      n.setAttribute("x1", "0");
      n.setAttribute("x2", String(STATS_GRAPH.w));
      n.setAttribute("y1", String(y));
      n.setAttribute("y2", String(y));
      return n;
    };
    const x = {};
    // the frame-rate block: its head (the key and the level's word), the numeral, "fps" or the state's words, the graph
    x.fps = stValue("st__fps", "", false, null);
    x.fps.num.classList.add("st__big");
    x.fpsUnit = h("span", "", "fps");
    x.fpsSay = h("span", "st__say");
    x.path = document.createElementNS(NS, "path");
    x.path.setAttribute("class", "g-line");
    const graph = document.createElementNS(NS, "svg");
    graph.setAttribute("viewBox", "0 0 " + STATS_GRAPH.w + " " + STATS_GRAPH.h);
    graph.setAttribute("preserveAspectRatio", "none");
    graph.setAttribute("aria-hidden", "true");
    graph.append(line("g-top", 0), line("g-base", STATS_GRAPH.h), x.path);
    x.gk = h("span", "st__gk");
    x.graphKey = null;
    const graphBox = h("div", "st__graph", graph, x.gk);
    graphBox.title = "Frame rate, last 5 minutes";
    x.fps.box = h("div", "st__fps", h("div", "st__head", h("span", "st__k", "FPS"), x.fps.w), x.fps.num,
                  h("div", "st__side", x.fpsUnit, x.fpsSay), graphBox);
    // the three tiles
    const tile = (key, unit, bar) => {
      const c = stValue("st__t", unit, false, bar);
      c.box = h("div", "st__t", h("span", "st__k", key), c.num, c.meter, c.w);
      return c;
    };
    x.temp = tile("GPU temp", "°C", "track");
    x.gload = tile("GPU load", "%", "fill");
    x.cload = tile("CPU load", "%", "fill");
    // priority 2: the limit line and the table
    x.lim = h("span", "st__lim");
    x.low = h("b");
    x.ms = h("b");
    const row = (key, unit, total, bar) => {
      const c = stValue("st__r", unit, total, bar);
      c.box = h("div", "st__r", h("span", "st__k", key), c.num, c.meter || h("i"), c.w);
      return c;
    };
    x.power = row("GPU power", "W", true, "fill");
    x.vram = row("GPU memory", "GB", true, "fill");
    x.mem = row("Memory", "GB", true, "fill");
    x.cpow = row("CPU power", "W", false, null);
    x.set = h("div", "st__set");
    x.setKey = null;
    // the line form's four items, in priority order; drawn at a level first
    const item = (name, key, unit) => {
      const c = stValue("st__i", unit, false, null);
      c.name = name;
      c.box = h("span", "st__i", h("span", "st__k", key), c.num, c.w);
      return c;
    };
    x.items = [item("fps", "FPS", ""), item("temp", "GPU", "°C"), item("gload", "GPU", "%"), item("cload", "CPU", "%")];
    x.line = h("div", "st__line", x.items.map((c) => c.box));
    x.more = h("span", "st__more");
    x.p2w = h("div", "st__p2w", h("div", "st__sub", x.lim, h("span", "", "1% low ", x.low), h("span", "", x.ms, " ms")),
              h("div", "st__p2", x.power.box, x.vram.box, x.mem.box, x.cpow.box));
    ui.stats.append(x.fps.box, h("div", "st__tiles", x.temp.box, x.gload.box, x.cload.box), x.p2w, x.set, x.line, x.more);
    // the game's server numbers: the line, and the line form's items with two of them after the frame rate;
    // made here, put into the panel by stServer
    x.srv = { on: false, cells: [item("fps", "FPS", ""), item("ping", "Ping", "ms"), item("loss", "Loss", "%")],
              more: [item("srv", "SRV", "fps"), item("ping", "PING", "ms")], pc: x.items };
    x.srv.line = h("div", "st__srv", h("span", "st__k st__src", "Server"), x.srv.cells.map((c) => c.box));
    x.srv.all = [x.items[0], ...x.srv.more, ...x.items.slice(1)];
    return x;
  }

  /* `service.stats.on` from a message: the row split or not. In a replay `on` is false (the service's). */
  function renderStats(svc) {
    const st = svc && stObj(svc.stats);
    const on = !!st && st.on === true && svc.mode !== "replay";
    if (on && !stp.cells) stp.cells = buildStats();
    if (on !== stp.on) {
      stp.on = on;
      if (on) ui.app.dataset.stats = "on";
      else delete ui.app.dataset.stats;
      show(ui.stats, on);
      if (on) drawStats(null);         // "?" until the first event
    }
    if (on) stLine(false);              // the view may have gone to or from the rig reference
  }
  function onStats(data) {             // the stream's `stats` event
    if (!stp.on) return;
    let d;
    try { d = JSON.parse(data); } catch (err) { return; }
    if (!stObj(d) || d.v !== 1) return;
    stp.at = Date.now();
    drawStats(d);
  }
  function statsTick() {               // on the one-second tick: an old number is never shown as live
    if (stp.on && !stp.stale && Date.now() - stp.at > STATS_STALE_MS) drawStats(null);
  }

  /* One value written: `v` is the event's {text, of, fill, level, word}, or null; `none` draws "–". The
     service's own "?" or "–" for a text (the server numbers) is no value: drawn as that mark, without a unit. */
  function stWrite(c, v, none) {
    let text = v ? stStr(v.text) : null;
    if (text === "?" || text === "–") { none = text === "–"; text = null; }
    const lv = text !== null && STATS_LEVEL[v.level] ? v.level : null;
    setText(c.v, text !== null ? text : none ? "–" : "?");
    const tot = text !== null && c.tot ? stStr(v.of) : null;
    setText(c.of, tot !== null ? "of" : "");
    if (c.tot) setText(c.tot, tot !== null ? tot : "");
    setText(c.u, text !== null ? c.unit : "");
    setClass(c.box, c.cls + (text === null ? (none ? " is-none" : " is-unk") : lv ? " " + STATS_LEVEL[lv] : ""));
    if (c.meter && c.meter.firstChild) {
      const fill = text !== null && num(v.fill) ? String(Math.max(0, Math.min(1, v.fill))) : "0";
      if (c.fill !== fill) { c.fill = fill; c.meter.style.setProperty("--v", fill); }
    }
    return lv;                         // no word and no mark: a level is its color alone (ST-17)
  }
  /* The event's `server` drawn: its line and the line form's two items put in with the first event that has
     the key and taken out with the first that has not; with no event to go by (`d` null: the stale rule)
     they stay as they are and read "?". Returns the block, or null. */
  function stServer(d) {
    const x = stp.cells, srv = x.srv;
    const s = d ? stObj(d.server) : null;
    if (d && !!s !== srv.on) {
      srv.on = !!s;
      x.items = s ? srv.all : srv.pc;
      if (s) x.p2w.prepend(srv.line);
      else for (const n of [srv.line, ...srv.more.map((c) => c.box)]) n.remove();   // stLine puts the two in
    }
    if (srv.on) for (const c of srv.cells) stWrite(c, s ? stObj(s[c.name]) : null, false);
    return s;
  }
  function drawStats(d) {
    const x = stp.cells;
    stp.stale = !d;
    ui.stats.classList.toggle("is-stale", !d);
    const g = d ? stObj(d.game) : null;
    const state = g && STATS_STATES.has(g.state) ? g.state : null;
    const none = !!state && STATS_DASH_STATES.has(state);          // "–": known to be nothing
    const f = state === "capturing" ? stObj(d.fps) : null;
    const gpu = d ? stObj(d.gpu) : null, cpu = d ? stObj(d.cpu) : null;
    // the frame rate
    const fpsV = f ? { text: f.text, level: f.level, word: f.word } : null;
    stWrite(x.fps, fpsV, none);
    show(x.fpsUnit, !!f && stStr(f.text) !== null);
    setText(x.fpsSay, state && state !== "capturing" && g ? stStr(g.word) || "" : "");
    setText(x.lim, f ? stStr(f.limit) || "" : "");
    setText(x.low, f && stStr(f.low) !== null ? f.low : none ? "–" : "?");
    setText(x.ms, f && stStr(f.ms) !== null ? f.ms : none ? "–" : "?");
    stGraph(f && d ? stObj(d.graph) : null);
    // the system's values
    stWrite(x.temp, gpu ? stObj(gpu.temp) : null, false);
    stWrite(x.gload, gpu ? stObj(gpu.load) : null, false);
    stWrite(x.cload, cpu ? stObj(cpu.load) : null, false);
    stWrite(x.power, gpu ? stObj(gpu.power) : null, false);
    stWrite(x.vram, gpu ? stObj(gpu.vram) : null, false);
    stWrite(x.mem, d ? stObj(d.mem) : null, false);
    stWrite(x.cpow, cpu ? stObj(cpu.power) : null, false);
    stSettings(d ? stObj(d.settings) : null);
    const srv = stServer(d);
    // the line form's items: the same values
    const vals = { fps: fpsV, temp: gpu ? stObj(gpu.temp) : null, gload: gpu ? stObj(gpu.load) : null, cload: cpu ? stObj(cpu.load) : null,
                   srv: srv ? stObj(srv.fps) : null, ping: srv ? stObj(srv.ping) : null };
    for (const c of x.items) c.level = stWrite(c, vals[c.name], c.name === "fps" && none);
    stLine(true);
  }
  /* The graph: one path, a gap where a bucket had no row, a point alone a dot (a zero-length segment with
     round caps); set only when the graph changed. The top's value at the right. */
  function stGraph(gr) {
    const x = stp.cells;
    const pts = gr && Array.isArray(gr.fps) ? gr.fps : null;
    const top = gr && num(gr.top) && gr.top > 0 ? gr.top : null;
    const key = pts && top !== null ? top + ":" + pts.join(",") : "";
    if (key === x.graphKey) return;
    x.graphKey = key;
    let path = "";
    if (key) {
      const step = pts.length > 1 ? STATS_GRAPH.w / (pts.length - 1) : 0;
      const at = (v) => Math.round(10 * STATS_GRAPH.h * (1 - Math.max(0, Math.min(1, v / top)))) / 10;
      let run = 0;
      for (let i = 0; i < pts.length; i++) {
        const v = pts[i];
        if (!num(v)) { run = 0; continue; }
        path += (run ? "L" : "M") + Math.round(10 * i * step) / 10 + " " + at(v);
        run += 1;
        if (run === 1 && !num(pts[i + 1])) path += "h0";
      }
    }
    x.path.setAttribute("d", path);
    setText(x.gk, key ? String(top) : "");
  }
  function stSettings(s) {             // the settings line: its parts as text, whole; "Settings ?" when unreadable
    const x = stp.cells;
    const parts = s && Array.isArray(s.parts) ? s.parts.filter((p) => stStr(p) !== null) : [];
    const key = parts.length ? JSON.stringify(parts) : "";
    if (key === x.setKey) return;
    x.setKey = key;
    x.set.textContent = "";
    for (const p of parts.length ? parts : ["Settings ?"]) x.set.appendChild(h("span", "", p));
    setClass(x.set, "st__set" + (parts.length ? "" : " is-unk"));
  }
  /* The line form: the items at a level first (bad, then warn), the rest in priority order; those that
     wrapped out of sight counted "+N". Measured only in that form and only after something it shows
     changed (`changed` false: a message, which measures only when the form just began). */
  function stLine(changed) {
    const x = stp.cells;
    const form = ui.app.dataset.view === "reference" && ui.app.dataset.rigFeed === "1";
    const began = form && !stp.lineForm;
    stp.lineForm = form;
    if (!form) { setText(x.more, ""); stp.lineKey = null; return; }
    const rank = (c) => (c.level === "bad" ? 0 : c.level === "warn" ? 1 : 2);
    const order = x.items.map((c, i) => [rank(c), i, c]).sort((a, b) => a[0] - b[0] || a[1] - b[1]).map((a) => a[2]);
    order.forEach((c, i) => { if (x.line.children[i] !== c.box) x.line.insertBefore(c.box, x.line.children[i] || null); });
    const key = order.map((c) => c.name + c.v.textContent + c.box.className).join("|");
    if (!began && (!changed || key === stp.lineKey)) return;
    stp.lineKey = key;
    const first = order[0].box.offsetTop;
    const out = order.filter((c) => c.box.offsetTop !== first).length;
    setText(x.more, out ? "+" + out : "");
  }

  // ---------------------------------------------------------------- the desk panel

  function buildPanel() {
    for (const [name, label, ic] of VIEW_LIST) {
      if (name === "reference") continue;
      const btn = h("button", "pick", icon(ic), h("span", "pick__t", label), h("span", "pick__auto", "auto"));
      btn.type = "button";
      btn.dataset.view = name;
      btn.setAttribute("aria-pressed", "false");
      btn.addEventListener("click", (e) => {
        if (btn.getAttribute("aria-pressed") === "true") { if (e.detail < 2) closePanel(); return; }
        change("/api/view", { view: name }, btn, "The view", closePanel, e);
      });
      ui.picks.appendChild(btn);
    }
    for (const mins of QUICK_MINUTES) {
      const btn = h("button", "qmin", icon("plus"), mins < 60 ? mins + " min" : (mins / 60) + " h");
      btn.type = "button";
      btn.addEventListener("click", (e) => {
        const label = ui.qlabel.value.trim() || QUICK_LABEL;
        change("/api/timers/add", { label: label.slice(0, 60), minutes: mins }, btn, "The timer", () => { ui.qlabel.value = ""; }, e);
      });
      ui.qmins.appendChild(btn);
    }
  }

  function renderPanel(b) {
    if (!b) return;
    const v = b.view;
    const picked = v.picked;
    for (const btn of ui.picks.children) {
      const name = btn.dataset.view;
      btn.setAttribute("aria-pressed", String(name === v.name));
      btn.classList.toggle("pick--auto", name === v.auto);
    }
    setText(ui.panelAuto, "Live: " + (VIEW_LABEL[v.auto] || v.auto));
    ui.panelAuto.title = v.why || "";
    show(ui.panelLive, !!picked);
    const quick = (b.timers || []).filter((x) => x.source === "quick");
    const key = JSON.stringify(quick);
    if (ui.qlist.dataset.key !== key) {
      ui.qlist.dataset.key = key;
      ui.qlist.textContent = "";
      qlistAt = Date.now();
      lives.panel = [];
      for (const tm of quick) {
        const del = h("button", "qdel", icon("x"), h("span", "sw__sr", "Remove"));
        del.type = "button";
        del.title = "Remove this timer";
        del.addEventListener("click", (e) => { if (!notTaken(e, qlistAt)) change("/api/timers/remove", { id: tm.id }, del, "The timer", null, e); });
        ui.qlist.appendChild(h("li", "qrow qrow--" + tm.state, t("b", "qrow__name", tm.label),
          tm.state === "running" ? timerFig(tm, "qrow__fig", lives.panel) : t("span", "qrow__state", tm.text), del));
      }
    }
    show(ui.qnone, quick.length === 0);
  }

  /* The page's own zoom (style.css zooms a very large window). */
  function zoom() {
    const z = parseFloat(getComputedStyle(document.documentElement).zoom);
    return z > 0 ? z : 1;
  }
  /* Screen pixels per layout pixel inside the frame:
     the root's zoom times the frame's own scale, which is 1 unless a layout forced on a window of
     the other shape is drawn smaller (or larger). Every position measured on the screen is divided
     by it before it is set as a length; a static test holds every getBoundingClientRect to that. */
  function drawnScale() {
    const f = ui.frame;
    if (!f || getComputedStyle(f).transform === "none") return zoom();   // the frame is the window: exactly the zoom
    const w = f.offsetWidth;               // a forced frame is 1920 or 1080 wide: no rounding in it
    return w ? f.getBoundingClientRect().width / w : zoom();
  }
  function openPanel() {                 // under its button, inside the frame: lengths from the frame's own box
    const r = ui.swMore.getBoundingClientRect(), f = ui.frame.getBoundingClientRect(), k = drawnScale();
    ui.panel.style.setProperty("--top", Math.round((r.bottom - f.top) / k + 6) + "px");
    ui.panel.style.setProperty("--right", Math.max(8, Math.round((f.right - r.right) / k)) + "px");
    show(ui.panel, true);
    ui.swMore.setAttribute("aria-expanded", "true");
  }
  function closePanel() {
    show(ui.panel, false);
    ui.swMore.setAttribute("aria-expanded", "false");
  }

  function toast(text) {
    const r = ui.swMore.getBoundingClientRect(), f = ui.frame.getBoundingClientRect(), k = drawnScale();
    ui.toast.style.setProperty("--right", Math.max(8, Math.round((f.right - r.right) / k)) + "px");
    ui.toast.textContent = "";
    ui.toast.append(icon("warn"), h("span", "", text), dismissButton("Dismiss the message", hideToast));   // shown again whatever was hidden
    show(ui.toast, true);
    toastUntil = Date.now() + TOAST_SECONDS * 1000;
  }
  function hideToast() {
    toastUntil = 0;
    show(ui.toast, false);
  }

  // ---------------------------------------------------------------- the settings pop-up

  /* The settings pop-up (stage S3): a modal <dialog>
     outside the frame, drawn at full size whatever the layout setting does to the page, opened by
     the gear and by the note's Settings button. Its four settings are the service's
     (data/config.json; the fourth, the Claude terminal on or off, since stage S4):
     a choice goes out with POST /api/settings, and the controls show what the
     message says the service runs with, never only what was clicked. A choice on its way keeps its
     control busy until a message carries it (SET_HOLD_MS at most); one that was refused goes back,
     with the reason under the control (the toast is on the page, behind the modal), and in the
     toast too when the pop-up was closed meanwhile. One change at a time, the desk panel's `busy`:
     a choice made while another is on its way is not sent, and its line says so. Nothing here runs
     on the tick or measures a box: its help lines
     are written when it opens, with each message, when the window is resized or the layout changes
     (writeFitNote hands on the frame's percentage) and when the browser's scheme changes. */
  const SET_HOLD_MS = 15000;           // a choice saved and not picked up yet keeps its control busy at most this long
  // The pop-up drawn smaller to fit (T674, the user's word of Dec 12; DECISIONS PG-2's exception for the pop-up,
  // ST-14): its small text's sizes, largest first, down to the 12 px floor. style.css holds a `.set[data-step="N"]`
  // rule for each N, and the static tests hold the two together. fitSettings picks the step.
  const SET_STEPS = "17 16 15 14 13 12";
  const SET_GROUPS = { appearance: "theme.appearance", orientation: "page.orientation", controls: "page.controls", terminal: "terminal.enabled",
                       frames: "frames.enabled", stats: "stats.enabled", tradedesk: "trade.enabled" };   // radio name -> key (frames: T619 stage F3; stats: T658 stage S3; tradedesk: plan T943 stage TD4)
  // The Claude terminal's help line (stage S4, "What the user sees"): the user's to change. Both "on"
  // wordings say that Off ends Claude's conversation at once, and where it is kept: there is no other
  // warning (no confirmation, the user's answer).
  const SET_TERM_HELP = {
    off: "Off: no Claude, and the views take the terminal's room. On starts Claude in the dashboard's own window. Changing it reloads every open dashboard page.",
    window: "Claude runs in this window's panel. Off ends Claude's conversation at once; it stays in Claude Code's own /resume list. Changing it reloads every open dashboard page.",
    tab: "Claude runs in the dashboard's own window, not in this tab. Off ends Claude's conversation at once; it stays in Claude Code's own /resume list. Changing it reloads every open dashboard page.",
    replay: "No terminal in a replay.",
  };
  // The Rig controls' help line (plan DX §5.8), by the word in force.
  const SET_CTL_HELP = {
    show: "The stick and throttle controls for the mode are listed on Travel, Mining, Salvage, Combat and Cargo.",
    hide: "Not listed on the views; their other blocks get the room. The rig reference still has every control.",
  };
  // The frame capture's help line (T619 stage F3): what it does, then the capture's state as the message
  // words it (service.frames.text: "Waiting for the game", "Capturing since 7:30 PM", the failure's words).
  const SET_FR_HELP = {
    what: "Measures the game's frame rate while you play and reads it per place when you quit. Kept on this PC.",
    replay: "No frame capture in a replay.",
  };
  // The stats panel's help line (T658 stage S3, the plan's words).
  const SET_ST_HELP = {
    what: "Live frame rate, load, temperature and power beside the Events feed. Samples once a second while a dashboard window is open.",
    replay: "No system stats in a replay.",
  };
  // The trade desk's help line (plan T943 R-G9: the sentence the user kept, Dec 17; plan T964 H-G7 adds the commodities'
  // names, the user's yes of Dec 17), the same in a replay, where the switch is disabled as System stats' is.
  // Plan T1000 T1 (Dec 18): the balance no longer goes out; the reader applies it here (DECISIONS ST-20). Plan T998
  // M-G5 (Dec 18): Trade has the desk too, and a press sends the star system (DECISIONS ST-21).
  const SET_TD_HELP = "On: Cargo and Trade have a trade desk. Only a press of its button goes online, to UEX, sc-trade.tools and " +
    "SC CargoDeck; it sends your ship, its hold, the names of the commodities you carry and the star system you are in, " +
    "nothing else about you; your balance stays on this PC.";
  const SET_BASE = /^\d{1,3},\d{1,3},\d{1,3}$/;
  // The page's own reading of the color field, for the swatch alone: Apply always sends what was
  // typed, and the service decides (theme.parse_base).
  const SET_TRIPLE = /^\s*(\d{1,3})\s*(?:,\s*|\s+)(\d{1,3})\s*(?:,\s*|\s+)(\d{1,3})\s*$/;
  const SET_RGB = /^\s*rgb\(\s*(\d{1,3})\s*(?:,\s*|\s+)(\d{1,3})\s*(?:,\s*|\s+)(\d{1,3})\s*\)\s*$/i;
  const SET_HEX = /^\s*#([0-9a-f]{2})([0-9a-f]{2})([0-9a-f]{2})\s*$/i;
  const SCHEME_DARK = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
  const sp = {
    dlg: $("settings"), gear: $("sw-gear"), noteBtn: $("fitnote-set"), x: $("set-x"), done: $("set-done"),
    gone: $("set-gone"), goneT: $("set-gone-t"), swatch: $("set-sw"), field: $("set-base"), apply: $("set-apply"),
    baseMsg: $("set-base-msg"), baseHelp: $("set-base-help"), baseFixed: $("set-base-fixed"), madeT: $("set-made-t"),
    appMsg: $("set-app-msg"), appHelp: $("set-app-help"),
    layErr: $("set-lay-err"), layMsg: $("set-lay-msg"), layMsgT: $("set-lay-msg-t"), layHelp: $("set-lay-help"),
    ctlErr: $("set-ctl-err"), ctlHelp: $("set-ctl-help"),
    termErr: $("set-term-err"), termHelp: $("set-term-help"),
    frErr: $("set-fr-err"), frHelp: $("set-fr-help"),
    stErr: $("set-st-err"), stHelp: $("set-st-help"),
    tdErr: $("set-td-err"), tdHelp: $("set-td-help"), tdPart: $("set-td-h").closest(".set__part"),   // plan T943 stage TD4
    box: $("settings").querySelector(".set__box"),
    lim: $("set-lim"), limReset: $("set-lim-reset"), limHelp: $("set-lim-help"), limErr: $("set-lim-err"),
  };
  let setNow = null;                  // what the last message says the service runs with (settingsOf), or null
  let setTyped = false;               // the color field holds text typed and not applied
  let setWait = null;                 // {key, value, line, el, timer}: a change answered, waiting for the message that carries it
  let setSaved = null;                // {key, value, line}: saved and not picked up yet, said under its control until it is
  let setDownOn = null;               // the target of the last press in the pop-up (a press in the field let go outside selects)
  let setPct = null;                  // the frame's drawn size in % (writeFitNote): the note's figure
  let setOpener = null;               // the control that opened it, to have the focus back
  let setRefocus = null;              // a radio group's name: its choice went out, so the focus goes back to it once it is enabled
  let setHeldLines = [];              // the lines saying a choice was not sent because another was on its way
  let setGoing = null;                // {key, value}: the choice on its way, from the click until its control is free
  const SET_NAMES = { "theme.base": "base color", "theme.appearance": "appearance", "page.orientation": "layout",
                      "page.controls": "Rig controls", "terminal.enabled": "Claude terminal",
                      "frames.enabled": "Frame rate capture", "stats.enabled": "System stats", "stats.limits": "Stats colors",
                      "trade.enabled": "Trade desk" };   // in the toast

  /* The six settings (frames.enabled since T619 stage F3) and what the service made of the base, from a message; its mode (a replay has
     no terminal). The terminal's switch is `service.terminal`, a boolean (stage S4): a message without
     one is not used. The Rig controls' word is `service.page.controls`: only "show" reads as Show, a
     message without it reads as Hide, the service's default since Dec 12 (ST-11; plan DX §5.8; the
     page's own copy is ctlWord, set in applyPage). */
  function settingsOf(svc) {
    const th = svc && svc.theme, pg = svc && svc.page, fr = svc && svc.frames, ss = svc && svc.stats, td = svc && svc.trade;
    if (!th || typeof th !== "object" || !pg || typeof pg !== "object") return null;
    if (typeof th.base !== "string" || !SET_BASE.test(th.base)) return null;
    if (!["dark", "light", "system"].includes(th.appearance) || !ORIENTS.has(pg.orientation)) return null;
    if (typeof svc.terminal !== "boolean") return null;
    return { base: th.base, appearance: th.appearance, orientation: pg.orientation, controls: pg.controls === "show" ? "show" : "hide",
             fixed: th.fixed === true,
             look: th.accent === "look", pale: num(th.pale) ? th.pale : 0, paleLight: num(th.pale_light) ? th.pale_light : 0,
             terminal: svc.terminal ? "on" : "off", live: svc.mode === "live",
             // T619 stage F3: `service.frames`, {on, state, text}; a message without it leaves the row disabled
             frames: fr && typeof fr.on === "boolean" ? (fr.on ? "on" : "off") : null,
             framesText: fr && typeof fr.text === "string" ? fr.text : null,
             // T658 stage S3: `service.stats.on`; a message without it leaves the row disabled
             stats: ss && typeof ss === "object" && typeof ss.on === "boolean" ? (ss.on ? "on" : "off") : null,
             // plan T943 stage TD4 (R-G9): `service.trade.enabled`; a message without it draws no Trade desk part
             trade: td && typeof td === "object" && typeof td.enabled === "boolean" ? (td.enabled ? "on" : "off") : null };
  }
  function typedColor(text) {         // [r, g, b] the field's text reads as, or null
    let m = SET_TRIPLE.exec(text) || SET_RGB.exec(text);
    if (m) {
      const rgb = m.slice(1, 4).map(Number);
      return rgb.every((v) => v <= 255) ? rgb : null;
    }
    m = SET_HEX.exec(text);
    return m ? m.slice(1, 4).map((x) => parseInt(x, 16)) : null;
  }
  function say(el, tone, text) {      // a line under a control: "bad" (the octagon), "warn" (the triangle), or hidden
    if (!tone) { show(el, false); if (sp.dlg.open) fitSettings(); return; }
    setClass(el, "set__msg" + (tone === "warn" ? " set__msg--warn" : ""));
    el.textContent = "";
    el.append(icon(tone === "warn" ? "warn" : "stop"), h("span", "", text));
    show(el, true);
    if (sp.dlg.open) fitSettings();
  }
  function lineOf(key) {
    return key === "theme.base" ? sp.baseMsg : key === "theme.appearance" ? sp.appMsg : key === "terminal.enabled" ? sp.termErr
      : key === "page.controls" ? sp.ctlErr : key === "frames.enabled" ? sp.frErr : key === "stats.enabled" ? sp.stErr
      : key === "trade.enabled" ? sp.tdErr : sp.layErr;
  }
  function settingNow(key) {
    return !setNow ? null : key === "theme.base" ? setNow.base : key === "theme.appearance" ? setNow.appearance
      : key === "terminal.enabled" ? setNow.terminal : key === "page.controls" ? setNow.controls
      : key === "frames.enabled" ? setNow.frames : key === "stats.enabled" ? setNow.stats
      : key === "trade.enabled" ? setNow.trade : setNow.orientation;
  }
  function radios(name) {
    return Array.from(sp.dlg.querySelectorAll('input[type="radio"][name="' + name + '"]'));
  }
  function windowWords() {            // the window as the layout's help line names it: its shape and its size
    const portrait = window.matchMedia && window.matchMedia("(orientation: portrait)").matches;   // the square counts as portrait, as in the stylesheet
    return { shape: portrait ? "portrait" : "landscape", size: "(" + innerWidth + " x " + innerHeight + ")" };
  }

  function renderSettings(svc) {      // a message: what the service runs with now
    setNow = settingsOf(svc);
    limNow = limitsOf(svc);
    if (limWait && limWait.timer !== null && limCarried(limWait.want)) limRelease();   // answered, and now in force
    if (limSaved && limCarried(limSaved.want)) { say(limSaved.line, null); limSaved = null; }
    if (setNow && setWait && settingNow(setWait.key) === setWait.value) releaseSetting();
    if (setNow && setSaved && settingNow(setSaved.key) === setSaved.value) { say(setSaved.line, null); setSaved = null; }
    ffbNow = ffbOf(svc);                // plan T693 stage B3b-2: force feedback's part and window
    if (ffbWait && ffbWait.timer !== null && ffbCarried()) ffbRelease();
    if (sp.dlg.open) fillSettings();
    else ffbFill();
  }
  /* The controls from what the service runs with, except a color field typed in and not applied,
     and a group whose choice is on its way. With no connection, or no message yet, the notice and
     every setting's control disabled (Close and Done stay). In a replay the terminal's two cells are
     disabled: a replay has no terminal. */
  function fillSettings() {
    const lost = setNow === null || !ui.offline.hidden;
    show(sp.gone, lost);
    if (lost) setText(sp.goneT, setNow === null && lastMessageAt === null
      ? "Connecting to the dashboard service."
      : "No connection: the dashboard service is not answering. Settings cannot be changed until it is back.");
    // a group whose choice is on its way, from the click (setGoing) until a message carries it (setWait):
    // a message that comes before the answer must not enable, check or refocus its cells (review T125 F1)
    const waiting = setWait ? setWait.key : setGoing ? setGoing.key : null;
    for (const name of Object.keys(SET_GROUPS)) {
      const key = SET_GROUPS[name];
      const replay = (key === "terminal.enabled" || key === "frames.enabled" || key === "stats.enabled" || key === "trade.enabled") && !!setNow && !setNow.live;
      const none = !!setNow && ((key === "frames.enabled" && setNow.frames === null) || (key === "stats.enabled" && setNow.stats === null)
                                || (key === "trade.enabled" && setNow.trade === null));   // an older service: no switch to show
      for (const r of radios(name)) {
        if (waiting !== key && setNow) r.checked = r.value === settingNow(key);
        r.disabled = lost || waiting === key || replay || none;
      }
      if (setRefocus === name && waiting !== key) refocusGroup();
    }
    if (setNow && !setTyped) sp.field.value = setNow.base;
    sp.field.disabled = lost || (!!setNow && setNow.fixed);
    limFill(lost);
    ffbFill();
    show(sp.baseHelp, !(setNow && setNow.fixed));
    show(sp.baseFixed, !!(setNow && setNow.fixed));
    if (setNow && setNow.fixed) setText(sp.baseFixed, "This service was started with --base " + setNow.base +
      ": the color is fixed until it is started without it.");
    writeSwatch();
    writeSetHelp();
  }
  /* A group's radio buttons are disabled while its choice is on its way, which drops the focus to
     <body>: once they are enabled again it goes back to the checked one, so the arrow keys keep
     working (review T081 F4). Not when the focus has moved on meanwhile, or the pop-up closed. */
  function refocusGroup() {
    const name = setRefocus;
    setRefocus = null;
    const a = document.activeElement;
    if (!sp.dlg.open || (a && a !== document.body && a !== sp.dlg)) return;
    const live = radios(name).filter((r) => !r.disabled);
    const r = live.find((x) => x.checked) || live[0];
    if (r) r.focus();
  }
  function writeSwatch() {            // the typed color itself, or hatched when it is not one; Apply only for another color
    const rgb = typedColor(sp.field.value);
    if (rgb) sp.swatch.style.setProperty("--typed", "rgb(" + rgb.join(",") + ")");
    sp.swatch.classList.toggle("set__sw--none", !rgb);
    sp.apply.disabled = sp.field.disabled || !setNow || (!!rgb && rgb.join(",") === setNow.base);
  }
  function writeSetHelp() {           // the help lines: what the service made of the base, the scheme now, the window
    if (setNow) {
      const dark = SCHEME_DARK ? SCHEME_DARK.matches : true;
      const shown = setNow.appearance === "light" || (setNow.appearance === "system" && !dark) ? setNow.paleLight : setNow.pale;
      setText(sp.madeT, setNow.look ? "No color in this base: a gray page, the look's own accent"
        : shown > 0 ? "Accent: this hue, quieter, because it is close to a status color" : "Accent: this hue at full strength");
      setText(sp.appHelp, "System follows this browser's light or dark setting, which is " + (dark ? "dark" : "light") +
        " now. By default that is Windows' app mode.");
    }
    writeSetLayout();
    if (setNow) setText(sp.ctlHelp, SET_CTL_HELP[setNow.controls]);   // the word in force, not the click
    writeSetTerm();
    writeSetFrames();
    writeSetStats();
    writeSetTrade();
    fitSettings();
  }
  /* The frame capture's help line (T619 stage F3): what it does, and while it is on, the state the
     message words (`service.frames.text`); in a replay, that a replay captures nothing. */
  function writeSetFrames() {
    if (!setNow) return;
    if (!setNow.live) { setText(sp.frHelp, SET_FR_HELP.replay); return; }
    const state = setNow.frames === "on" && setNow.framesText ? " " + setNow.framesText + "." : "";
    setText(sp.frHelp, SET_FR_HELP.what + state);
  }
  /* The stats panel's help line (T658 stage S3): what it does; in a replay, that a replay has none. */
  function writeSetStats() {
    if (!setNow) return;
    setText(sp.stHelp, setNow.live ? SET_ST_HELP.what : SET_ST_HELP.replay);
  }
  /* The trade desk's part (plan T943 stage TD4, R-G9): drawn only while the message carries `service.trade`; its help
     line the user's sentence. */
  function writeSetTrade() {
    show(sp.tdPart, !!setNow && setNow.trade !== null);
    setText(sp.tdHelp, SET_TD_HELP);
  }

  /* The stats panel's amber and red numbers, "Stats colors" (T658 stage S6: plan section 9, R29 and R30; the
     design is STATS.md, "Settings pop-up"). The rows are built from the message alone (`service.stats.limits`:
     each entry's key, label, unit, `low`, the pair in force and `rec`), in its order: no table of labels, units
     or ranges here. A row is sent when Enter is pressed in one of its fields, or when the focus leaves the row
     (not when the window loses it), with both fields holding digits and a pair other than the one in force;
     the fields take digits only, four at most (typed or pasted, the rest is dropped), and the service decides the rest. Nothing changes until a
     message carries it: a row sent keeps what was typed, busy, until a message has its pair (SET_HOLD_MS at
     most); a refused one shows the service's words on its line, as text, marks the fields that were changed,
     and goes back to the numbers in force. A row typed in and not sent keeps what was typed when a message
     comes. One change at a time with the other settings (`busy`, heldBack). The reset sends "recommended" and
     is disabled while `custom` is false. In a replay the fields and the reset are disabled, and the help line
     says why, as the other rows' do. */
  const LIM_DIGITS = /^\d{1,4}$/;
  let limNow = null;                  // the message's block: {custom, rows: [{key, label, unit, low, warn, bad, rec}]}, or null
  const limEls = new Map();           // key -> the row drawn: {row, name, warn, bad, units, sub, msg, typed, invalid}
  let limWait = null;                 // {want, key, timer}: a change on its way ("" the reset's key; timer null until answered)
  let limSaved = null;                // {want, line}: saved and not read back yet, said on its line until a message has it

  function limitsOf(svc) {            // the message's block, each row checked; null when it has none
    const ss = svc && svc.stats;
    if (!ss || typeof ss !== "object" || !Array.isArray(ss.limits)) return null;
    const whole = (n) => Number.isInteger(n) && n >= 0;
    const rows = [], seen = new Set();
    for (const r of ss.limits) {
      if (!r || typeof r !== "object" || typeof r.key !== "string" || !r.key || seen.has(r.key)) continue;
      if (typeof r.label !== "string" || typeof r.unit !== "string" || !whole(r.warn) || !whole(r.bad)) continue;
      seen.add(r.key);
      const rec = r.rec && typeof r.rec === "object" && whole(r.rec.warn) && whole(r.rec.bad) ? { warn: r.rec.warn, bad: r.rec.bad } : null;
      rows.push({ key: r.key, label: r.label, unit: r.unit, low: r.low === true, warn: r.warn, bad: r.bad, rec: rec });
    }
    return { custom: ss.custom === true, rows: rows };
  }
  function limRow(key) {
    return limNow ? limNow.rows.find((r) => r.key === key) || null : null;
  }
  function limCarried(want) {         // the numbers in force are the ones sent
    if (!limNow) return false;
    if (want === "recommended") return !limNow.custom;
    return Object.keys(want).every((k) => { const r = limRow(k); return !!r && r.warn === want[k].warn && r.bad === want[k].bad; });
  }
  function limBuild() {               // the rows: built again only when the message's keys or their order change
    const keys = limNow ? limNow.rows.map((r) => r.key) : [];
    if (keys.join("\n") === Array.from(limEls.keys()).join("\n")) return;
    for (const ed of limEls.values()) ed.row.remove();
    limEls.clear();
    for (const r of limNow ? limNow.rows : []) {
      const field = (which) => {
        const inp = h("input", "");
        inp.type = "text";
        inp.inputMode = "numeric";
        inp.autocomplete = "off";
        inp.spellcheck = false;
        inp.dataset.lim = which;
        return inp;
      };
      const ed = { name: h("b", ""), sub: h("span", ""), warn: field("warn"), bad: field("bad"), units: [h("span", ""), h("span", "")],
                   msg: h("p", "set__msg"), typed: false, invalid: [] };
      ed.msg.setAttribute("role", "alert");
      ed.msg.hidden = true;
      ed.row = h("div", "lim__r", h("span", "lim__name", ed.name, ed.sub),
                 h("label", "lim__in", ed.warn, ed.units[0]), h("label", "lim__in", ed.bad, ed.units[1]), ed.msg);
      ed.row.dataset.key = r.key;
      sp.lim.append(ed.row);
      limEls.set(r.key, ed);
    }
  }
  /* The rows from the message: the numbers in force in every field not typed in, the changed mark on a field
     that is not its recommended number, the refused mark, the busy row; the reset; the help line. */
  function limFill(lost) {
    if (lost === undefined) lost = setNow === null || !ui.offline.hidden;
    limBuild();
    const replay = !!setNow && !setNow.live;
    let differ = 0;
    for (const r of limNow ? limNow.rows : []) {
      const ed = limEls.get(r.key);
      const going = !!limWait && limWait.key === r.key;
      const unit = r.unit.split(" ")[0];           // in the field: the unit's first word ("%" of "% of limit")
      setText(ed.name, r.label);
      for (const u of ed.units) setText(u, unit);
      const off = !!r.rec && (r.warn !== r.rec.warn || r.bad !== r.rec.bad);
      if (r.rec) differ += (r.warn !== r.rec.warn ? 1 : 0) + (r.bad !== r.rec.bad ? 1 : 0);
      setText(ed.sub, r.unit + ", " + (r.low ? "below" : "above") + (off ? " · recommended " + r.rec.warn + " / " + r.rec.bad : ""));
      for (const inp of [ed.warn, ed.bad]) {
        const which = inp.dataset.lim, box = inp.parentNode;
        if (!ed.typed && !going && inp.value !== String(r[which])) inp.value = String(r[which]);
        inp.disabled = lost || replay;
        inp.readOnly = going;
        const label = r.label + ", " + (which === "warn" ? "amber" : "red");
        if (inp.getAttribute("aria-label") !== label) inp.setAttribute("aria-label", label);
        const changed = !!r.rec && inp.value !== String(r.rec[which]);
        if (changed) box.dataset.changed = "1"; else delete box.dataset.changed;
        if (ed.invalid.includes(which)) box.setAttribute("aria-invalid", "true"); else box.removeAttribute("aria-invalid");
        if (going) box.setAttribute("aria-busy", "true"); else box.removeAttribute("aria-busy");
      }
    }
    const resetGoing = !!limWait && limWait.key === "";
    sp.limReset.disabled = lost || replay || !limNow || !limNow.custom || resetGoing;
    if (resetGoing) sp.limReset.setAttribute("aria-busy", "true"); else sp.limReset.removeAttribute("aria-busy");
    if (!setNow) return;
    setText(sp.limHelp, replay ? SET_ST_HELP.replay + " Its colors cannot be changed here."
      : !limNow ? "This dashboard service sends no stats colors."
      : (differ === 0 ? "Every number is the recommended one." : (differ === 1 ? "One number differs" : differ + " numbers differ") +
         " from the recommended ones.") + " A pair is saved on Enter, or when you leave its row.");
  }
  function limInput(e) {              // typed: digits only, four at most; the row keeps it until it is sent or left unchanged
    const inp = e.target, row = inp.closest(".lim__r");
    const ed = row ? limEls.get(row.dataset.key) : null;
    if (!ed || !inp.dataset.lim) return;
    const clean = inp.value.replace(/\D+/g, "").slice(0, 4);
    if (clean !== inp.value) inp.value = clean;
    ed.typed = true;
    ed.invalid = [];
    limFill();
  }
  function limTry(key) {              // Enter, or the focus left the row: send its pair when it is whole and changed
    const ed = limEls.get(key), r = limRow(key);
    if (!ed || !r || !setNow || !setNow.live || ed.warn.disabled) return;
    if (limWait && limWait.key === key) return;    // its own pair is on its way
    const w = ed.warn.value, b = ed.bad.value;
    if (!LIM_DIGITS.test(w) || !LIM_DIGITS.test(b)) return;     // a field empty: nothing is sent
    const pair = { warn: Number(w), bad: Number(b) };
    if (pair.warn === r.warn && pair.bad === r.bad) {            // the pair in force: nothing to send
      ed.typed = false;
      limFill();
      return;
    }
    if (busy || setWait || limWait) { heldBack(ed.msg); return; }
    const want = {};
    want[key] = pair;
    sendLimits(want, key);
  }
  function limReset() {
    if (sp.limReset.disabled || !setNow) return;
    if (busy || setWait || limWait) { heldBack(sp.limErr); return; }
    sendLimits("recommended", "");
  }
  /* One change of the limits: `want` the pairs, or "recommended" (`key` ""). As sendSetting: busy until a
     message carries it; a refusal worded on the row's line (the reset's under it), and in the toast too when
     the pop-up was closed meanwhile. */
  async function sendLimits(want, key) {
    const ed = key ? limEls.get(key) : null;
    const line = ed ? ed.msg : sp.limErr;
    busy = true;
    setGoing = { key: "stats.limits", value: want };
    limWait = { want: want, key: key, timer: null };
    if (ed) ed.invalid = [];
    say(line, null);
    if (limSaved && limSaved.line === line) limSaved = null;
    limFill();
    let res = null, timedOut = false;
    try {
      res = await request("/api/settings", { key: "stats.limits", value: want });
    } catch (err) {
      res = null;
      timedOut = !!err && err.name === "TimeoutError";   // then the write may have been made
    }
    const a = res && res.answer;
    if (res && res.status === 200 && a && a.ok === true) {
      if (a.applied === false) {
        limSaved = { want: want, line: line };
        say(line, "warn", "Saved. The service has not picked it up yet.");
      }
      limWait.timer = setTimeout(() => guarded("settings", limRelease), SET_HOLD_MS);
      if (limCarried(want)) { limRelease(); return; }     // the message came first
      if (sp.dlg.open) fillSettings();
      return;
    }
    const r = ed ? limRow(key) : null;
    const changed = ed && res && res.status === 400
      ? [ed.warn, ed.bad].filter((inp) => !r || inp.value !== String(r[inp.dataset.lim])).map((inp) => inp.dataset.lim) : [];
    limWait = null;
    limFree();
    if (ed) { ed.typed = false; ed.invalid = changed; }    // back to the numbers in force
    const text = settingRefusal(res, "stats.limits", timedOut);
    say(line, "bad", text);
    if (sp.dlg.open) fillSettings();
    else toast("Settings, " + SET_NAMES["stats.limits"] + ": " + text);
  }
  function limFree() {                // as releaseControl, for the limits' rows and the reset (their busy marks are limFill's)
    busy = false;
    setGoing = null;
    for (const line of setHeldLines) say(line, null);
    setHeldLines = [];
  }
  function limRelease() {             // the message carried the change, or SET_HOLD_MS passed: free again
    const w = limWait;
    if (!w) return;
    limWait = null;
    clearTimeout(w.timer);
    const ed = w.key ? limEls.get(w.key) : null;
    if (ed) ed.typed = false;
    limFree();
    // "Saved, not picked up yet" goes too: after SET_HOLD_MS the rows show only the numbers in force
    if (limSaved && limSaved.want === w.want) { say(limSaved.line, null); limSaved = null; }
    if (sp.dlg.open) fillSettings();
    else limFill();
  }

  /* The pop-up drawn smaller to fit (T674; DECISIONS PG-2's exception for the pop-up, ST-14): at full size
     while its box holds everything, otherwise at the largest of SET_STEPS at which it does, and at the last
     (12 px) it scrolls inside itself. Run when it opens, when the window is resized, after each fill and when
     a line under a control is shown or hidden; when nothing moved (the step, the box's size, which follows the
     window, and its content's height) it measures once and changes nothing. */
  let setFitKey = null;
  function fitSettings() {
    if (!sp.dlg.open) { setFitKey = null; return; }
    setFitKey = fitDialog(sp.dlg, sp.box, setFitKey);
  }
  /* The one rule for both dialogs (the settings pop-up and force feedback's window, plan T693 stage B3b-2), each
     with its own key: the step that fits, measured again only when the key moved. Returns the new key. */
  function fitDialog(d, box, last) {
    const keyNow = () => (d.dataset.step || "") + " " + box.clientWidth + " " + box.clientHeight + " " + box.scrollHeight;
    if (keyNow() === last) return last;
    const fits = () => box.scrollHeight <= box.clientHeight + 1;
    delete d.dataset.step;
    if (!fits()) {
      for (const n of SET_STEPS.split(" ")) {
        d.dataset.step = n;
        if (fits()) break;
      }
    }
    return keyNow();
  }
  function writeSetLayout() {         // the layout's help line, and the amber note when the frame is drawn to fit
    if (!setNow) return;
    const w = windowWords(), want = setNow.orientation;
    const fitted = want !== "auto" && want !== w.shape;
    if (fitted) {
      const how = setPct === null ? "drawn smaller or larger to fit it" : "drawn at " + setPct + " % to fit it";
      const text = setPct === null ? "" : setPct < 100 ? ", so its text is smaller than usual" : setPct > 100 ? ", so its text is larger than usual" : "";
      setText(sp.layMsgT, "This window is " + w.shape + " " + w.size + ": the " + want + " layout is " + how + text + ".");
      setText(sp.layHelp, "Follow the window draws the layout that fits this window at full size.");
    } else if (want === "auto") {
      setText(sp.layHelp, "This window is " + w.shape + " " + w.size + ", and so is the layout. Turn the display in Windows and the layout follows.");
    } else {
      setText(sp.layHelp, "Always " + want + ". This window is " + w.shape + " " + w.size + ", so the layout is at full size.");
    }
    show(sp.layMsg, fitted);
  }
  /* The terminal's help line (stage S4): from the message, and from whether this page is the window
     with a terminal panel (served with the terminal on, live, and a panel its stream let in: `status`
     or `taken`; while loading, broken or locked out it is the tab's wording, review T125 F2).
     While a change is on its way, and until the page reloads for it, it says the change is coming. */
  function writeSetTerm() {
    if (!setNow) return;
    const key = "terminal.enabled";
    const going = setGoing && setGoing.key === key && !(setSaved && setSaved.key === key) ? setGoing.value : null;
    const turning = !setNow.live ? null : going || (setNow.terminal !== (TERM_ON ? "on" : "off") ? setNow.terminal : null);
    setText(sp.termHelp, !setNow.live ? SET_TERM_HELP.replay
      : turning ? "Turning the terminal " + turning + ". Every open dashboard page reloads when the service has it."
      : setNow.terminal === "off" ? SET_TERM_HELP.off
      : TERM_ON && ["status", "taken"].includes(tm.phase) ? SET_TERM_HELP.window : SET_TERM_HELP.tab);
  }

  function openSettings(e) {
    if (sp.dlg.open || (e && e.detail > 1)) return;
    closePanel();
    setOpener = e && e.currentTarget ? e.currentTarget : sp.gear;
    setTyped = false;
    sp.field.removeAttribute("aria-invalid");
    for (const el of [sp.baseMsg, sp.appMsg, sp.layErr, sp.ctlErr, sp.termErr, sp.frErr, sp.stErr, sp.tdErr, fw.err]) if (!setSaved || el !== setSaved.line) say(el, null);
    for (const [key, ed] of limEls) {              // the limits' rows start from the numbers in force
      if (!limWait || limWait.key !== key) ed.typed = false;
      ed.invalid = [];
      if (!limSaved || ed.msg !== limSaved.line) say(ed.msg, null);
    }
    if (!limSaved || sp.limErr !== limSaved.line) say(sp.limErr, null);
    fillSettings();
    sp.dlg.showModal();
    fitSettings();
    sp.gear.setAttribute("aria-expanded", "true");
  }
  function closedSettings() {         // the dialog's own close (X, Done, Escape, the dimmed page)
    sp.gear.setAttribute("aria-expanded", "false");
    setTyped = false;
    setDownOn = null;
    setRefocus = null;
    const back = setOpener;
    setOpener = null;
    if (back && back.isConnected && (document.activeElement === document.body || !document.activeElement)) back.focus();
  }

  /* One setting sent. `el` is the control marked busy (Apply, or a cell's label); `line` the line
     under it for what comes back. A change that was taken waits for the message that carries it;
     one saved and not read back yet says so in the amber line's style; a refusal is worded here. */
  async function sendSetting(key, value, el, line) {
    busy = true;
    setGoing = { key: key, value: value };
    el.setAttribute("aria-busy", "true");
    say(line, null);
    if (setSaved && setSaved.key === key) setSaved = null;   // a new choice for it: the old line goes
    if (setNow) writeSetTerm();                    // the terminal's line says the change is coming
    let res = null, timedOut = false;
    try {
      res = await request("/api/settings", { key: key, value: value });
    } catch (err) {
      res = null;
      timedOut = !!err && err.name === "TimeoutError";   // then the write may have been made
    }
    const a = res && res.answer;
    if (res && res.status === 200 && a && a.ok === true && typeof a.value === "string") {
      if (a.applied === false) {
        setSaved = { key: key, value: a.value, line: line };
        say(line, "warn", "Saved. The service has not picked it up yet.");
      }
      if (key === "theme.base") setTyped = false;
      if (settingNow(key) === a.value) {           // the message came first
        releaseControl(el);
        if (sp.dlg.open) fillSettings();
        return;
      }
      setWait = { key: key, value: a.value, line: line, el: el,
                  timer: setTimeout(() => guarded("settings", releaseSetting), SET_HOLD_MS) };
      if (sp.dlg.open) fillSettings();
      return;
    }
    releaseControl(el);
    if (key === "theme.base" && res && res.status === 400) sp.field.setAttribute("aria-invalid", "true");
    const text = settingRefusal(res, key, timedOut);
    say(line, "bad", text);
    if (sp.dlg.open) fillSettings();               // a refused choice goes back to what the service runs with
    else toast("Settings, " + SET_NAMES[key] + ": " + text);   // closed meanwhile: its line is out of sight (T081 F3)
  }
  function settingRefusal(res, key, timedOut) {
    const why = res && res.answer && typeof res.answer.error === "string" ? res.answer.error : "";
    if (!res && timedOut) return "The dashboard service did not answer within " + REQUEST_SECONDS +
      " s, so whether it was saved is not known. What is shown is what the service runs with.";
    if (!res) return "The dashboard service did not answer. Nothing was changed.";
    if (res.status === 403) return "This page is out of date. Reload it.";
    if (res.status === 400) return "Not taken: " + (why || "the service refused it") + "." +
      (key === "theme.base" ? " The color is unchanged." : " Nothing was changed.");
    return "Not saved: " + (why || "the service answered " + res.status) + ".";
  }
  function releaseControl(el) {
    busy = false;
    setGoing = null;
    el.removeAttribute("aria-busy");
    for (const line of setHeldLines) say(line, null);   // free again: "not sent" no longer holds
    setHeldLines = [];
  }
  function heldBack(line) {           // a choice dropped while another is on its way says so under its control
    if (!busy && !setWait) return;
    say(line, "warn", "Not sent: another setting is still on its way. Try again in a moment.");
    if (!setHeldLines.includes(line)) setHeldLines.push(line);
  }
  function releaseSetting() {         // the message carried the change, or SET_HOLD_MS passed: the controls are free
    const w = setWait;
    if (!w) return;
    setWait = null;
    clearTimeout(w.timer);
    releaseControl(w.el);
    // "Saved, not picked up yet" goes too: after SET_HOLD_MS the pop-up shows only what the service runs with
    if (setSaved && setSaved.key === w.key) { say(setSaved.line, null); setSaved = null; }
    if (sp.dlg.open) fillSettings();
  }

  function applyBase() {
    if (sp.apply.disabled || !setNow) return;
    if (busy) { if (sp.apply.getAttribute("aria-busy") !== "true") heldBack(sp.baseMsg); return; }   // its own: busy shows it
    sp.field.removeAttribute("aria-invalid");
    sendSetting("theme.base", sp.field.value, sp.apply, sp.baseMsg);
  }
  function chooseSetting(e) {         // a radio's change: sent at once, its group disabled until the message carries it
    const r = e.target;
    const key = SET_GROUPS[r.name];
    if (!key) return;
    if (busy || !setNow || setWait) {   // not now: the cells show what is in force again, and the line says why
      fillSettings();
      if (setNow) heldBack(lineOf(key));
      return;
    }
    setRefocus = r.name;
    for (const other of radios(r.name)) other.disabled = true;
    sendSetting(key, r.value, r.closest(".seg__b") || r, lineOf(key));
  }

  // ---------------------------------------------------------------- force feedback

  /* Force feedback on the page (plan T693 stage B3b-2; DECISIONS TM-27, ST-18). Everything comes from the
     message's `service.ffb` (STATE.md, "Force feedback"), checked again here (ffbOf) and written as text; null or
     absent, nothing of it is drawn or reachable. Three places: the band's FFB row under LAMP (drawBand), the
     settings pop-up's first part (#set-ffb: the switch, the state line, "Strength and effects") and the window of
     its own (#ffbw), opened over the pop-up. A change goes out with POST /api/ffb as a setting does: one at a time
     with every other setting (`busy`, heldBack), its control busy until a message carries it (SET_HOLD_MS at most),
     a refusal worded on its line and the control back at the value in force. The effect rows are the message's,
     in its order: no list of effects and no cap figure here. A number field takes digits only, three at most;
     Enter, or the focus leaving its row, sends it when it is 0 to 100 and not the number in force; over 100 it is
     marked and not sent; Arrow Up and Down move it by 5 inside 0 to 100. */
  const FFB_KINDS = new Set(["live", "rest", "dry", "fault", "unknown"]);
  const FFB_NAME = /^[a-z][a-z0-9_]{0,31}$/;
  const FFB_DIGITS = /^\d{1,3}$/;
  const FFB_NONE = "The effects are listed while the force feedback service runs.";
  const FFB_BAD = "The service could not read its settings file, so force feedback is off and the other values are the last " +
                  "it read. Nothing here can be changed until the file is fixed or deleted: deleted, it goes back to the defaults.";
  const fw = {
    sec: $("set-ffb"), state: $("set-ffb-state"), bad: $("set-ffb-bad"), badT: $("set-ffb-bad-t"), err: $("set-ffb-err"),
    open: $("set-ffb-open"), help: $("set-ffb-help"),
    dlg: $("ffbw"), box: $("ffbw").querySelector(".set__box"), part: $("ffbw").querySelector(".set__part"), x: $("ffbw-x"),
    done: $("ffbw-done"), gone: $("ffbw-gone"), goneT: $("ffbw-gone-t"), wstate: $("ffbw-state"), wbad: $("ffbw-bad"),
    wbadT: $("ffbw-bad-t"), werr: $("ffbw-err"), grid: $("ffbw-grid"), none: $("ffbw-none"), cap: $("ffbw-cap"),
  };
  let ffbNow = null;                  // the message's block, checked (ffbOf), or null
  let ffbWait = null;                 // {key, value, line, el, timer}: a change on its way (timer null until answered)
  let ffbFitKey = null;               // the window's fit key (fitDialog)
  let ffbDownOn = null;               // the target of the last press in the window (a press and release on the dimmed page closes it)
  let ffbCapDrawn = null;             // the cap line's figure as drawn
  const ffbEls = new Map();           // "master" or an effect's name -> {row, name, sub, radios, field, box, msg, typed, invalid}

  function ffbOf(svc) {               // the block, each field checked; null when there is none
    const f = svc && svc.ffb;
    if (!f || typeof f !== "object" || Array.isArray(f)) return null;
    const str = (x) => (typeof x === "string" ? x : "");
    const pct = (x) => (num(x) && x >= 0 && x <= 100 ? x : null);
    const known = f.known === true && FFB_KINDS.has(f.kind) && f.kind !== "unknown" && typeof f.word === "string" && f.word !== "";
    const rows = [], seen = new Set();
    for (const e of Array.isArray(f.effects) ? f.effects : []) {
      if (!e || typeof e !== "object" || typeof e.name !== "string" || !FFB_NAME.test(e.name) || seen.has(e.name)) continue;
      seen.add(e.name);
      rows.push({ name: e.name, label: str(e.label) || e.name, text: str(e.text),
                  on: typeof e.on === "boolean" ? e.on : null, strength: pct(e.strength) });
    }
    return { known: known, kind: known ? f.kind : "unknown", word: known ? f.word : "?",
             text: str(f.text) || (known ? "" : "The service's status is not known."),
             enabled: typeof f.enabled === "boolean" ? f.enabled : null, invalid: f.settings === "invalid",
             master: pct(f.master), cap: num(f.cap) && f.cap > 0 && f.cap <= 100 ? f.cap : null, rows: rows };
  }
  function ffbWord(tag) {             // the FFB word: the lamp's square (its ::before), the octagon of a fault, the word
    const w = { icon: icon("stop"), t: h("span", "") };
    w.el = h(tag, "ffb ffb--unknown", w.icon, w.t);
    return w;
  }
  function ffbDrawWord(w, f) {
    setClass(w.el, "ffb ffb--" + f.kind);
    roShow(w.icon, f.kind === "fault");
    setText(w.t, f.word);
  }
  function ffbPct(x) {                // a figure as it is when whole, else with one decimal
    return Number.isInteger(x) ? String(x) : x.toFixed(1);
  }
  function ffbValue(key) {            // the value in force for a key of POST /api/ffb ("on" / "off" or a number), or null
    const f = ffbNow;
    if (!f) return null;
    if (key === "enabled") return f.enabled === null ? null : f.enabled ? "on" : "off";
    if (key === "master") return f.master;
    const dot = key.lastIndexOf("."), r = f.rows.find((x) => x.name === key.slice(0, dot));
    if (!r) return null;
    return key.slice(dot + 1) === "on" ? (r.on === null ? null : r.on ? "on" : "off") : r.strength;
  }
  function ffbCarried() {
    return !!ffbWait && ffbValue(ffbWait.key) === ffbWait.value;
  }
  function ffbRadios(name) {
    return Array.from(document.querySelectorAll('input[type="radio"][name="' + name + '"]'));
  }
  function ffbStateLine(p) {          // a state line: the word, then the status's sentence
    if (!p.ffbW) { p.ffbW = ffbWord("span"); p.ffbT = h("span", ""); p.append(p.ffbW.el, p.ffbT); }
    ffbDrawWord(p.ffbW, ffbNow);
    setText(p.ffbT, ffbNow.text);
  }
  function ffbRow(name) {             // an effect's row: its name and line, Off / On, the strength field
    const ed = { name: h("b", ""), sub: h("span", ""), radios: [], msg: h("p", "set__msg"), typed: false, invalid: false };
    const seg = h("div", "seg");
    seg.setAttribute("role", "radiogroup");
    for (const v of ["off", "on"]) {
      const r = h("input", "");
      r.type = "radio";
      r.name = "ffbe-" + name;
      r.value = v;
      r.dataset.ffb = name + ".on";
      ed.radios.push(r);
      seg.append(h("label", "seg__b", r, h("span", "", v === "on" ? "On" : "Off")));
    }
    ed.seg = seg;
    ed.field = h("input", "");
    ed.field.type = "text";
    ed.field.inputMode = "numeric";
    ed.field.autocomplete = "off";
    ed.field.spellcheck = false;
    ed.field.dataset.ffb = name + ".strength";
    ed.box = h("label", "lim__in", ed.field, h("span", "", "%"));
    ed.msg.setAttribute("role", "alert");
    ed.msg.hidden = true;
    ed.row = h("div", "lim__r", h("span", "lim__name", ed.name, ed.sub), seg, ed.box, ed.msg);
    ed.row.dataset.key = name;
    return ed;
  }
  function ffbBuild() {               // the rows: built again only when the message's names or their order change
    const names = ffbNow ? ffbNow.rows.map((r) => r.name) : [];
    const drawn = Array.from(ffbEls.keys()).filter((k) => k !== "master");
    if (names.join("\n") === drawn.join("\n")) return;
    for (const k of drawn) { ffbEls.get(k).row.remove(); ffbEls.delete(k); }
    for (const name of names) {
      const ed = ffbRow(name);
      fw.grid.append(ed.row);
      ffbEls.set(name, ed);
    }
  }
  function ffbField(ed, key, value, off) {   // a strength field: the value in force unless typed in or on its way
    const going = !!ffbWait && ffbWait.key === key;
    if (!ed.typed && !going) {
      const v = value === null ? "" : String(value);
      if (ed.field.value !== v) ed.field.value = v;
    }
    ed.field.disabled = off;
    ed.field.readOnly = going;
    if (ed.invalid) ed.box.setAttribute("aria-invalid", "true"); else ed.box.removeAttribute("aria-invalid");
    if (going) ed.box.setAttribute("aria-busy", "true"); else ed.box.removeAttribute("aria-busy");
  }
  function ffbFill() {                // both places from the message; the window closes when the block goes
    const f = ffbNow;
    show(fw.sec, !!f);
    if (!f) {
      if (fw.dlg.open) fw.dlg.close();
      return;
    }
    const lost = setNow === null || !ui.offline.hidden;
    const off = lost || f.invalid;
    // the switch, one setting in two places: both follow the message; unchecked while the file is invalid
    const going = !!ffbWait && ffbWait.key === "enabled";
    for (const r of ffbRadios("ffb").concat(ffbRadios("ffbw"))) {
      if (!going) r.checked = f.enabled !== null && r.value === (f.enabled ? "on" : "off");
      r.disabled = off || going;
    }
    ffbStateLine(fw.state);
    ffbStateLine(fw.wstate);
    setText(fw.badT, FFB_BAD);
    setText(fw.wbadT, FFB_BAD);
    show(fw.bad, f.invalid);
    show(fw.wbad, f.invalid);
    fw.part.classList.toggle("ffbset--invalid", f.invalid);
    const on = f.rows.filter((r) => r.on === true).length;
    setText(fw.help, "Overall strength " + (f.master === null ? "?" : ffbPct(f.master) + " %") +
      (f.rows.length ? ", " + on + " of " + f.rows.length + " effects on." : ". " + FFB_NONE));
    // the window
    show(fw.gone, lost && fw.dlg.open);
    setText(fw.goneT, setNow === null && lastMessageAt === null ? "Connecting to the dashboard service."
      : "No connection: the dashboard service is not answering. Settings cannot be changed until it is back.");
    ffbBuild();
    ffbField(ffbEls.get("master"), "master", f.master, off);
    for (const r of f.rows) {
      const ed = ffbEls.get(r.name);
      setText(ed.name, r.label);
      setText(ed.sub, r.text);
      if (ed.seg.getAttribute("aria-label") !== r.label + ", plays") ed.seg.setAttribute("aria-label", r.label + ", plays");
      if (ed.field.getAttribute("aria-label") !== r.label + ", strength") ed.field.setAttribute("aria-label", r.label + ", strength");
      const goingOn = !!ffbWait && ffbWait.key === r.name + ".on";
      for (const x of ed.radios) {
        if (!goingOn) x.checked = r.on !== null && x.value === (r.on ? "on" : "off");
        x.disabled = off || goingOn;
      }
      ffbField(ed, r.name + ".strength", r.strength, off);
    }
    show(fw.none, !f.rows.length);
    const cap = f.cap === null ? null : ffbPct(f.cap);
    if (cap !== ffbCapDrawn || !fw.cap.firstChild) {
      ffbCapDrawn = cap;
      fw.cap.textContent = "";
      if (cap === null) fw.cap.append(h("b", "ffbset__q", "?"), " The service's status is not known.");   // not `.q`: the page's quality badge
      else fw.cap.append(h("b", "", cap + " %"), " of the base's full force is the most the service sends, whatever is set here." +
                         " Each strength is a share of its effect's own size.");
    }
    if (fw.dlg.open) ffbFit();
  }
  function ffbFit() {
    if (!fw.dlg.open) { ffbFitKey = null; return; }
    ffbFitKey = fitDialog(fw.dlg, fw.box, ffbFitKey);
  }
  function ffbSay(line, tone, text) { // a line under a control, then the window fitted again
    say(line, tone, text);
    if (fw.dlg.open) ffbFit();
  }
  function ffbOpen(e) {
    if (fw.dlg.open || !ffbNow || (e && e.detail > 1)) return;
    for (const ed of ffbEls.values()) {             // the rows start from the values in force
      if (!ffbWait || ffbWait.el !== ed.box) ed.typed = false;
      ed.invalid = false;
      if (!ffbWait || ffbWait.line !== ed.msg) say(ed.msg, null);
    }
    if (!ffbWait || ffbWait.line !== fw.werr) say(fw.werr, null);
    fw.dlg.showModal();
    ffbFill();
    ffbFit();
  }
  function ffbClosed() {              // the window's own close (X, Done, Escape, the dimmed page): Settings stays open
    ffbFitKey = null;
    ffbDownOn = null;
    for (const ed of ffbEls.values()) if (!ffbWait || ffbWait.el !== ed.box) ed.typed = false;
    const a = document.activeElement;
    if (fw.open.isConnected && !fw.open.hidden && (!a || a === document.body || fw.dlg.contains(a))) fw.open.focus();
  }
  function ffbChoose(e) {             // an Off / On: sent at once, its cells disabled until the message carries it
    const r = e.target;
    const key = r.dataset.ffb || "enabled";
    const ed = key === "enabled" ? null : ffbEls.get(key.slice(0, key.lastIndexOf(".")));
    const line = r.name === "ffb" ? fw.err : r.name === "ffbw" ? fw.werr : ed ? ed.msg : null;
    if (!ffbNow || !line || busy || setWait || limWait || ffbWait) {   // not now: the cells show what is in force again
      ffbFill();
      if (line) heldBack(line);
      return;
    }
    sendFfb(key, r.value, r.closest(".seg__b") || r, line);
  }
  function ffbTry(name) {             // Enter, or the focus left the row: send its number when it is whole, in range and changed
    const ed = ffbEls.get(name);
    if (!ed || !ffbNow || ed.field.disabled) return;
    const key = name === "master" ? "master" : name + ".strength";
    if (ffbWait && ffbWait.key === key) return;    // its own number is on its way
    const v = ed.field.value;
    if (!FFB_DIGITS.test(v)) return;               // empty: nothing is sent
    const n = Number(v);
    if (n > 100) { ed.invalid = true; ffbFill(); return; }
    if (n === ffbValue(key)) { ed.typed = false; ed.invalid = false; ffbFill(); return; }
    if (busy || setWait || limWait) { heldBack(ed.msg); return; }
    sendFfb(key, n, ed.box, ed.msg);
  }
  function ffbInput(e) {              // typed: digits only, three at most; the row keeps it until it is sent or left unchanged
    const inp = e.target, row = inp.closest(".lim__r");
    const ed = row ? ffbEls.get(row.dataset.key) : null;
    if (!ed || inp !== ed.field) return;
    const clean = inp.value.replace(/\D+/g, "").slice(0, 3);
    if (clean !== inp.value) inp.value = clean;
    ed.typed = true;
    ed.invalid = false;
    ffbFill();
  }
  function ffbStep(ed, by) {          // Arrow Up / Down: by 5 inside 0 to 100, from what the field holds
    const key = ed === ffbEls.get("master") ? "master" : ed.row.dataset.key + ".strength";
    if (ed.field.disabled || ed.field.readOnly) return;
    const base = FFB_DIGITS.test(ed.field.value) ? Number(ed.field.value) : ffbValue(key) || 0;
    ed.field.value = String(Math.max(0, Math.min(100, base + by)));
    ed.typed = true;
    ed.invalid = false;
    ffbFill();
  }
  /* One change of force feedback, as sendSetting: busy until a message carries it; a refusal worded on its line
     (and in the toast when both dialogs were closed meanwhile), the control back at the value in force. */
  async function sendFfb(key, value, el, line) {
    busy = true;
    setGoing = { key: "ffb." + key, value: value };
    ffbWait = { key: key, value: value, line: line, el: el, timer: null };
    el.setAttribute("aria-busy", "true");
    ffbSay(line, null);
    ffbFill();
    let res = null, timedOut = false;
    try {
      res = await request("/api/ffb", { key: key, value: value });
    } catch (err) {
      res = null;
      timedOut = !!err && err.name === "TimeoutError";   // then the write may have been made
    }
    const a = res && res.answer;
    if (res && res.status === 200 && a && a.ok === true) {
      ffbWait.timer = setTimeout(() => guarded("settings", ffbRelease), SET_HOLD_MS);
      if (ffbCarried()) { ffbRelease(); return; }  // the message came first
      ffbFill();
      return;
    }
    ffbWait = null;
    releaseControl(el);
    for (const ed of ffbEls.values()) if (ed.box === el) { ed.typed = false; ed.invalid = !!res && res.status === 400; }
    const text = ffbRefusal(res, key, timedOut);
    ffbSay(line, "bad", text);
    ffbFill();
    if (!sp.dlg.open) toast("Force feedback: " + text);
  }
  function ffbRefusal(res, key, timedOut) {
    const why = res && res.answer && typeof res.answer.error === "string" ? res.answer.error : "";
    if (!res && timedOut) return "The dashboard service did not answer within " + REQUEST_SECONDS +
      " s, so whether it was saved is not known. What is shown is what the service runs with.";
    if (!res) return "The dashboard service did not answer. Nothing was changed.";
    if (res.status === 403) return "This page is out of date. Reload it.";
    const now = ffbValue(key);
    const still = now === null ? "" : typeof now === "number" ? " It still runs with " + ffbPct(now) + " %." : " It is still " + now + ".";
    return (res.status === 400 ? "Not taken: " : "Not saved: ") + (why || "the service answered " + res.status) + "." + still;
  }
  function ffbRelease() {             // the message carried the change, or SET_HOLD_MS passed: free again
    const w = ffbWait;
    if (!w) return;
    ffbWait = null;
    clearTimeout(w.timer);
    for (const ed of ffbEls.values()) if (ed.box === w.el) ed.typed = false;
    releaseControl(w.el);
    if (sp.dlg.open) fillSettings();
    else ffbFill();
  }
  function wireFfb() {
    ffbEls.set("master", { row: fw.grid.querySelector(".ffbset__master"), field: fw.grid.querySelector('input[data-ffb="master"]'),
                           box: fw.grid.querySelector(".ffbset__master .lim__in"), msg: fw.grid.querySelector(".ffbset__master .set__msg"),
                           typed: false, invalid: false });
    fw.open.addEventListener("click", (e) => guarded("settings", () => ffbOpen(e)));
    fw.x.addEventListener("click", () => fw.dlg.close());
    fw.done.addEventListener("click", () => fw.dlg.close());
    fw.dlg.addEventListener("close", () => guarded("settings", ffbClosed));
    fw.dlg.addEventListener("pointerdown", (e) => { ffbDownOn = e.target; });
    fw.dlg.addEventListener("click", (e) => {
      const down = ffbDownOn;
      ffbDownOn = null;
      if (e.target === fw.dlg && down === fw.dlg) fw.dlg.close();
    });
    // Tab stays inside, as in the settings pop-up: Tab on Done goes to Close, Shift+Tab on Close (or from the start) to Done
    document.addEventListener("keydown", (e) => {
      if (!fw.dlg.open || e.key !== "Tab" || e.altKey || e.ctrlKey || e.metaKey) return;
      const a = document.activeElement;
      const start = !a || a === document.body || a === fw.dlg || a === $("ffbw-h");
      if (!e.shiftKey && a === fw.done) { e.preventDefault(); fw.x.focus(); }
      else if (e.shiftKey && (a === fw.x || start)) { e.preventDefault(); fw.done.focus(); }
    });
    fw.dlg.addEventListener("change", (e) => { if (e.target.type === "radio") guarded("settings", () => ffbChoose(e)); });
    fw.grid.addEventListener("input", (e) => guarded("settings", () => ffbInput(e)));
    fw.grid.addEventListener("keydown", (e) => {
      const row = e.target.closest ? e.target.closest(".lim__r") : null;
      const ed = row ? ffbEls.get(row.dataset.key) : null;
      if (!ed || e.target !== ed.field) return;
      if (e.key === "Enter") { e.preventDefault(); guarded("settings", () => ffbTry(row.dataset.key)); }
      else if (e.key === "ArrowUp" || e.key === "ArrowDown") { e.preventDefault(); guarded("settings", () => ffbStep(ed, e.key === "ArrowUp" ? 5 : -5)); }
    });
    fw.grid.addEventListener("focusout", (e) => {
      const row = e.target.closest ? e.target.closest(".lim__r") : null;
      if (!row || (e.relatedTarget && row.contains(e.relatedTarget)) || !document.hasFocus()) return;   // still in the row, or the window left
      guarded("settings", () => ffbTry(row.dataset.key));
    });
  }

  function wireSettings() {
    sp.gear.addEventListener("click", openSettings);
    sp.noteBtn.addEventListener("click", openSettings);
    sp.x.addEventListener("click", () => sp.dlg.close());
    sp.done.addEventListener("click", () => sp.dlg.close());
    sp.dlg.addEventListener("close", () => guarded("settings", closedSettings));
    // a press and a release both on the <dialog> itself are on the dimmed page (its content is one
    // box, which scrolls): a press in the color field let go out there is a selection, and stays open
    sp.dlg.addEventListener("pointerdown", (e) => { setDownOn = e.target; });
    sp.dlg.addEventListener("click", (e) => {
      const down = setDownOn;
      setDownOn = null;
      if (e.target === sp.dlg && down === sp.dlg) sp.dlg.close();
    });
    // Tab stays inside: Chromium's modal lets the focus go on past its last control (to the window
    // itself, seen in headless Edge 158), so Tab on Done goes to Close and Shift+Tab on Close to
    // Done; both are always there and never disabled. Shift+Tab from where the focus starts does
    // the same: the heading, the <dialog> itself (a click on its text) and <body> (where a control
    // that went disabled drops it; review T081 F4). The listener is on the document, since a key
    // pressed with the focus on <body> never reaches the dialog.
    document.addEventListener("keydown", (e) => {
      if (!sp.dlg.open || fw.dlg.open || e.key !== "Tab" || e.altKey || e.ctrlKey || e.metaKey) return;   // force feedback's window over it keeps its own
      const a = document.activeElement;
      const start = !a || a === document.body || a === sp.dlg || a === $("set-h");
      if (!e.shiftKey && a === sp.done) { e.preventDefault(); sp.x.focus(); }
      else if (e.shiftKey && (a === sp.x || start)) { e.preventDefault(); sp.done.focus(); }
    });
    sp.field.addEventListener("input", () => { setTyped = true; guarded("settings", writeSwatch); });
    sp.field.addEventListener("keydown", (e) => { if (e.key === "Enter") { e.preventDefault(); applyBase(); } });
    sp.apply.addEventListener("click", applyBase);
    // force feedback's switch (plan T693 stage B3b-2) goes out with POST /api/ffb, not as a setting of config.json
    sp.dlg.addEventListener("change", (e) => { if (e.target.type === "radio") guarded("settings", () => (e.target.name === "ffb" ? ffbChoose(e) : chooseSetting(e))); });
    // the limits' rows (T658 stage S6): typed, Enter, the focus leaving a row; the reset
    sp.lim.addEventListener("input", (e) => guarded("settings", () => limInput(e)));
    sp.lim.addEventListener("keydown", (e) => {
      if (e.key !== "Enter" || !e.target.dataset || !e.target.dataset.lim) return;
      e.preventDefault();
      const row = e.target.closest(".lim__r");
      if (row) guarded("settings", () => limTry(row.dataset.key));
    });
    sp.lim.addEventListener("focusout", (e) => {
      const row = e.target.closest ? e.target.closest(".lim__r") : null;
      if (!row || (e.relatedTarget && row.contains(e.relatedTarget)) || !document.hasFocus()) return;   // still in the row, or the window left
      guarded("settings", () => limTry(row.dataset.key));
    });
    sp.limReset.addEventListener("click", () => guarded("settings", limReset));
    window.addEventListener("resize", () => { if (sp.dlg.open) guarded("settings", fitSettings); if (fw.dlg.open) guarded("settings", ffbFit); });
    wireFfb();
    if (SCHEME_DARK && SCHEME_DARK.addEventListener) {
      SCHEME_DARK.addEventListener("change", () => { if (sp.dlg.open) guarded("settings", writeSetHelp); });
    }
  }

  /* A change through the service. Nothing on the page changes until the next message carries
     it; a refusal, or no answer at all, is said in the toast. The controls stay busy until a
     message has redrawn what the change moved (CHANGE_HOLD_MS at most), so a second click lands
     on what the user then sees; the second click of a double click (`detail` 2) is ignored. */
  async function change(path, body, btn, what, onOk, ev) {
    if (busy || (ev && ev.detail > 1)) return;
    busy = true;
    if (btn) btn.setAttribute("aria-busy", "true");
    const sentAt = Date.now();
    let taken = false;
    try {
      const res = await request(path, body);
      const a = res.answer;
      if (a && a.ok === true) {
        hideToast();
        taken = true;
        if (onOk) onOk(a);
      } else {
        toast(refusal(res.status, a, what));
      }
    } catch (err) {
      toast(err && err.name === "TimeoutError"
        ? "Not taken: the dashboard service did not answer within " + REQUEST_SECONDS + " s. " + what + " may be unchanged."
        : "Not taken: the dashboard service did not answer. " + what + " is unchanged.");
    } finally {
      if (taken) holdUntilRedrawn(btn, sentAt);
      else releaseControls(btn);
    }
  }
  let held = null;                    // {btn, timer}: a change answered, waiting for its message
  let lastRenderAt = 0;
  function holdUntilRedrawn(btn, sentAt, done) {
    // the message may have come before the answer: then the page shows it already
    const wait = lastRenderAt >= sentAt ? MOVED_MS : CHANGE_HOLD_MS;
    held = { btn: btn, done: done || null, timer: setTimeout(() => { if (held) releaseControls(held.btn, held.done); }, wait) };
  }
  function releaseControls(btn, done) {
    if (held) { clearTimeout(held.timer); held = null; }
    busy = false;
    if (btn) btn.removeAttribute("aria-busy");
    if (done) guarded("picker", done);
  }
  /* Changes sent one after another inside one busy span (stage P4b: the desk panel's Clear sends the
     ores, then the place): the first refused sends no more. The toast and the hold until a message
     has redrawn are change()'s; `done` hears the end of the span. */
  async function changeSteps(steps, btn, ev, done) {
    if (busy || (ev && ev.detail > 1)) return;
    busy = true;
    if (btn) btn.setAttribute("aria-busy", "true");
    const sentAt = Date.now();
    let taken = false, what = steps.length ? steps[0].what : "";
    try {
      for (const s of steps) {
        what = s.what;
        const res = await request(s.path, s.body);
        const a = res.answer;
        if (!(a && a.ok === true)) { toast(refusal(res.status, a, s.what)); break; }
        hideToast();
        taken = true;
      }
    } catch (err) {
      toast(err && err.name === "TimeoutError"
        ? "Not taken: the dashboard service did not answer within " + REQUEST_SECONDS + " s. " + what + " may be unchanged."
        : "Not taken: the dashboard service did not answer. " + what + " is unchanged.");
    } finally {
      if (taken) holdUntilRedrawn(btn, sentAt, done);
      else releaseControls(btn, done);
    }
  }
  function afterRedraw() {            // a message was drawn: a held change is shown, after a moment to settle
    lastRenderAt = Date.now();
    if (held) {
      clearTimeout(held.timer);
      const b = held.btn, d = held.done;
      held.timer = setTimeout(() => releaseControls(b, d), MOVED_MS);
    }
  }
  /* A pointer click that is not taken: the second of a double click, or one at the place of the
     click before it less than MOVED_MS after the list under it was redrawn (the pointer did not
     move: what is under it slid there). A click from the keyboard (`detail` 0) is always taken. */
  const moved = (at) => Date.now() - at < MOVED_MS;
  let clickPrev = null, clickNow = null;
  document.addEventListener("click", (e) => {
    if (e.detail >= 1) { clickPrev = clickNow; clickNow = [e.clientX, e.clientY]; }
  }, true);
  function notTaken(e, at) {
    if (!e || e.detail === 0) return false;
    if (e.detail > 1) return true;
    return moved(at) && !!clickPrev && Math.abs(clickNow[0] - clickPrev[0]) < 6 && Math.abs(clickNow[1] - clickPrev[1]) < 6;
  }
  function refusal(status, a, what) {
    const why = a && typeof a.error === "string" ? a.error : "";
    if (status === 503 && why.startsWith("it could not be saved")) return "Not taken: " + why + ".";
    if (status === 503) return "Not taken: the service is busy reading the game log. Try again in a moment.";
    if (status === 403) return "Not taken: this page is out of date. Reload it.";
    if (status === 400) return "Not taken: " + (why || "the service refused it") + ".";
    return "Not taken (" + (status || "no answer") + ")" + (why ? ": " + why : "") + ". " + what + " is unchanged.";
  }

  function wire() {
    buildPanel();
    wireSettings();                   // the gear and the settings pop-up (stage S3)
    ui.app.dataset.rigFeed = RIG_FEED_LINES;
    ui.swLive.addEventListener("click", (e) => {
      if (ui.swLive.getAttribute("aria-pressed") === "true") return;
      change("/api/view/live", {}, ui.swLive, "The view", null, e);
    });
    ui.swRig.addEventListener("click", (e) => {
      if (ui.swRig.getAttribute("aria-pressed") === "true") return;
      change("/api/view", { view: "reference" }, ui.swRig, "The view", closePanel, e);
    });
    ui.swMore.addEventListener("click", (e) => { if (e.detail > 1) return; if (ui.panel.hidden) openPanel(); else closePanel(); });
    ui.pickbarLive.addEventListener("click", (e) => change("/api/view/live", {}, ui.pickbarLive, "The view", null, e));
    ui.panelLive.addEventListener("click", (e) => change("/api/view/live", {}, ui.panelLive, "The view", closePanel, e));
    document.addEventListener("pointerdown", (e) => {
      if (!ui.panel.hidden && !ui.panel.contains(e.target) && !ui.swMore.contains(e.target)) closePanel();
    });
    document.addEventListener("keydown", (e) => {
      if (e.key !== "Escape") return;
      const panel = !ui.panel.hidden;
      closePanel();
      hideToast();
      if (!panel) gjEscape(e);         // one thing a press: the desk panel first, then the guild jobs
    });
    ui.toast.addEventListener("click", hideToast);
    window.addEventListener("resize", () => { if (!ui.panel.hidden) openPanel(); });
  }

  // ---------------------------------------------------------------- requests

  /* A changing request: the token in its header, a JSON body. Resolves to {status, answer};
     rejects only when no answer came. */
  async function request(path, body) {
    const r = await fetch(path, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-SCDash-Token": TOKEN },
      body: JSON.stringify(body || {}),
      cache: "no-store",
      signal: AbortSignal.timeout(REQUEST_SECONDS * 1000),
    });
    let answer = null;
    try { answer = await r.json(); } catch (err) { answer = null; }
    return { status: r.status, answer: answer };
  }
  /* The documented hook: resolves to the parsed answer whatever the status. */
  async function post(path, body) {
    const res = await request(path, body);
    if (res.answer === null) throw new Error("no JSON answer (" + res.status + ")");
    return res.answer;
  }
  /* A private stream (a route behind the server's PRIVATE guard, such as stage 4b's terminal
     output): fetch() sends the token header and the browser's Sec-Fetch-Site, which an
     EventSource cannot. The response is close-delimited HTTP/1.0 in the event-stream format;
     each `data:` line goes to onData(text, event), the service's keepalives excepted.
     Reconnects by itself after `retryMs` (or the
     server's `retry:`) until the returned function is called. Stage 4b-D: `opts.answer(status)`, when
     given, hears each answer's HTTP status first and may return the wait before the next try in ms
     (a number), or false to ask no more; `opts.lost()` hears each connection's end. */
  function openPrivateStream(path, onData, retryMs, opts) {
    let stopped = false, controller = null, retry = retryMs || 3000;
    const o = opts || {};
    async function run() {
      while (!stopped) {
        controller = new AbortController();
        let wait = null;
        try {
          const r = await fetch(path, { headers: { "X-SCDash-Token": TOKEN }, cache: "no-store",
                                        signal: controller.signal });
          if (o.answer) wait = o.answer(r.status);
          if (!r.ok && r.body) r.body.cancel().catch(() => {});
          if (r.ok && r.body && wait !== false) {
            const reader = r.body.getReader(), dec = new TextDecoder();
            let buf = "";
            for (;;) {
              const { value, done } = await reader.read();
              if (done) break;
              buf += dec.decode(value, { stream: true });
              let cutAt;
              while ((cutAt = buf.indexOf("\n\n")) >= 0) {
                const block = buf.slice(0, cutAt);
                buf = buf.slice(cutAt + 2);
                let event = "message";
                const data = [];
                for (const line of block.split("\n")) {
                  if (line.startsWith("data: ")) data.push(line.slice(6));
                  else if (line.startsWith("event: ")) event = line.slice(7);
                  else if (line.startsWith("retry: ")) retry = parseInt(line.slice(7), 10) || retry;
                }
                if (data.length && event !== "keepalive") onData(data.join("\n"), event);
              }
            }
          }
        } catch (err) { /* dropped or aborted: try again below */ }
        if (wait === false) stopped = true;
        if (o.lost && !stopped) o.lost();
        if (!stopped) await new Promise((res) => setTimeout(res, typeof wait === "number" ? wait : retry));
      }
    }
    run();
    return function stop() { stopped = true; if (controller) controller.abort(); };
  }

  // ---------------------------------------------------------------- the Claude terminal (stage 4b-D)

  /* xterm.js (web/vendor/xterm/, 6.0.0, never edited) in the terminal region, on the program the service
     runs (dashboard/STATE.md, "The terminal"). Only when the page was served with the terminal on, in
     live mode: otherwise nothing of it loads, no wrapper is installed and the one terminal request is
     the ticket's (a replay with the region says so in words). In order: the window's one-time ticket is
     taken from the address (and the fragment removed) and, in live mode, posted to /api/terminal/enter
     whether the terminal is on or off (stage S4: so the window keeps its key when the terminal is
     turned on); two wrappers go in, once;
     xterm.css, xterm.js and addon-fit.js load as files of their own; the terminal is made and fitted,
     its size posted, and only then is the stream opened, which may start the program.
     - Output is bytes: each `out` is base64 to bytes to term.write (a piece can end inside a character).
       `reset` is a full reset (ESC c, which calls term.reset()) written in the output's own order. From a
       reset until the replay up to `live` is drawn, nothing xterm.js
       emits is sent: kept output holds the program's old questions, which xterm.js would answer.
     - Input is onData's text and nothing else (onBinary is never forwarded): one request at a time,
       what is typed meanwhile joined and sent next, in pieces that never split a surrogate pair.
     - Nothing typed or shown is kept here beyond xterm.js's own scrollback: no storage, no log, and the
       keys waiting are dropped whenever no program runs.
     - The page never takes the focus: no window.focus(), no dialog, no window. The terminal takes the
       keyboard when the window is given the focus and nothing else on the page holds it, or on a click. */
  const TERM_ON = document.documentElement.dataset.terminal === "on";
  const TERM_LIVE = document.documentElement.dataset.mode === "live";
  const TERM_PIECE = 8192;            // UTF-16 units in one key request at most (the service takes 8,192 characters)
  const TERM_FAILS = 5;               // key requests failed in a row that drop what is waiting
  const TERM_FIT_MS = 100;            // the fit runs at most once in this long
  const TERM_LOCKED_MS = 30000;       // a page that is not the window asks again at most this often
  const TERM_RETRY_MS = 3000;         // the stream's wait before a new try, until the server's retry: says
  const TERM_LINE_HEIGHT = 1;         // box-drawing lines join at 1 (the captures)
  const TERM_COLS = [20, 400], TERM_ROWS = [5, 200];   // the sizes the service takes
  const TERM_RIS = new Uint8Array([0x1b, 0x63]);        // ESC c, a full reset, written in the output's own order
  // The words of each state (the stage brief's table; the user's to change), and the choices: [key, words, act].
  const TERM_WORDS = {
    loading: "Loading the terminal…",
    broken: "The terminal's files could not be loaded.",
    replay: "No terminal in a replay.",
    locked: "The Claude terminal runs only in the dashboard's own window. Open it with the SC Dashboard shortcut. If this is that window, close it and open it again.",
    keyless: "This window's key to the Claude terminal could not be kept. Close the window and open it again with the SC Dashboard shortcut.",
    taken: "The Claude terminal is open in another dashboard window.",
    idle: "Claude is not running.",
    interrupted: "The dashboard service restarted, so the Claude session ended.",
    starting: "Starting Claude…",
    failed: "Claude could not be started.",
    missing: "Claude Code was not found on this PC.",
  };
  const TERM_CHOICES = {
    broken: [["Enter", "try again", "files"]],
    taken: [["Enter", "use it here", "take"]],
    idle: [["Enter", "start Claude", "new"]],
    interrupted: [["Enter", "continue it", "resume"], ["N", "start a new one", "new"]],
    exited: [["Enter", "start again", "new"], ["R", "continue the last conversation", "resume"]],
    failed: [["Enter", "try again", "new"]],
    missing: [["Enter", "look again", "new"]],
  };
  const tm = {
    el: $("terminal"), screen: $("term-screen"), mark: $("term-mark"), hint: $("term-hint"), caution: $("term-caution"),
    end: $("term-end"), strip: $("term-state"), words: $("term-words"), why: $("term-why"), install: $("term-install"),
    choices: $("term-choices"), probes: $("term-probes"),
    phase: "off",                     // off, replay, loading, broken, locked, keyless, taken, or "status" (the stream's)
    status: null,                     // the stream's last status object
    term: null, fit: null, stop: null,
    gen: 0, replaying: false, cut: false,
    queue: "", sending: false, seq: 0, seqRun: null, fails: 0,
    posted: null, sizing: false, sizeAgain: false, fitTimer: null, fitAt: 0,
    keyless: false, acting: false, drawn: "", wrapped: false,
  };

  /* The window's ticket: `#t=<ticket>` is taken, and the fragment leaves the address at once, whatever
     the post does; the ticket lives in this call and the post alone. */
  function termTakeTicket() {
    const url = new URL(document.URL);
    if (!url.hash.startsWith("#t=")) return null;
    history.replaceState(null, "", url.pathname + url.search);
    const m = /^#t=([A-Za-z0-9_-]{1,256})$/.exec(url.hash);
    return m ? m[1] : null;
  }

  /* xterm.js styles itself in two ways a policy without 'unsafe-inline' blocks: <style> elements it
     makes (they get the nonce the server put in the page's meta line) and style attributes set as a
     string (each becomes the style object's text, which the policy allows). Installed once, only with
     the terminal on; nothing else is wrapped. */
  function termWrap() {
    if (tm.wrapped) return;
    tm.wrapped = true;
    const meta = document.querySelector('meta[name="scdash-style-nonce"]');
    const nonce = meta ? meta.getAttribute("content") : "";
    const make = Document.prototype.createElement;
    Document.prototype.createElement = function (name, options) {
      const el = make.call(this, name, options);
      if (nonce && String(name).toLowerCase() === "style") el.setAttribute("nonce", nonce);
      return el;
    };
    const set = Element.prototype.setAttribute;
    Element.prototype.setAttribute = function (name, value) {
      if (String(name).toLowerCase() === "style" && this.style) { this.style.cssText = String(value); return undefined; }
      return set.call(this, name, value);
    };
  }

  function termLoadOne(el) {          // resolves when the element's file loaded, rejects when it failed
    return new Promise((res, rej) => {
      el.addEventListener("load", () => res(el));
      el.addEventListener("error", () => { el.remove(); rej(new Error("not loaded")); });
    });
  }
  /* The three files, each an element of its own (the two scripts end in a comment with no line break:
     joined, the second's first line would be swallowed). The stylesheet goes before the page's own. */
  async function termFiles() {
    if (!document.querySelector("link.term-vendor")) {
      const link = document.createElement("link");
      link.className = "term-vendor";
      link.setAttribute("rel", "stylesheet");
      const done = termLoadOne(link);
      link.setAttribute("href", "/vendor/xterm/xterm.css");
      const own = document.querySelector('link[rel="stylesheet"]');
      if (own) own.before(link); else document.head.appendChild(link);
      await done;
    }
    if (typeof window.Terminal !== "function") {
      const s = document.createElement("script");
      s.async = false;
      const done = termLoadOne(s);
      s.setAttribute("src", "/vendor/xterm/xterm.js");
      document.head.appendChild(s);
      await done;
    }
    if (!window.FitAddon || typeof window.FitAddon.FitAddon !== "function") {
      const s = document.createElement("script");
      s.async = false;
      const done = termLoadOne(s);
      s.setAttribute("src", "/vendor/xterm/addon-fit.js");
      document.head.appendChild(s);
      await done;
    }
    if (typeof window.Terminal !== "function" || !window.FitAddon) throw new Error("not loaded");
  }

  /* The ticket first of all, before the page's first request; posted once, in live mode, the terminal
     on or off (stage S4). The rest only with the terminal on. */
  async function termStart() {
    const ticket = termTakeTicket();
    if (!TERM_LIVE) { if (TERM_ON) termPhase("replay"); return; }
    if (TERM_ON) termPhase("loading");
    if (ticket !== null) {
      try {
        const r = await request("/api/terminal/enter", { ticket: ticket });
        tm.keyless = r.status === 503;
      } catch (err) { /* no answer: the stream says what this window may do */ }
    }
    if (!TERM_ON) return;
    termWrap();
    termBoot();
  }

  /* Stage S4, the reload rule: a live page whose
     message carries the other switch than the one it was served with (TERM_ON, read once at the load)
     closes its streams and loads again, so its policy, its region and xterm.js are a fresh page's. A
     page younger than TERM_RELOAD_MS waits until it is that old and looks again at the newest message:
     no page reloads more often than that, whatever the service serves. Nothing is kept in storage. */
  const TERM_RELOAD_MS = 3000;
  let termReloadTimer = null;
  function termReload(on) {           // true when the page is going away now
    if (!TERM_LIVE || on === TERM_ON) return false;
    const age = performance.now();    // since this page's navigation began
    if (age < TERM_RELOAD_MS) {
      if (termReloadTimer === null) {
        termReloadTimer = setTimeout(() => {
          termReloadTimer = null;
          const svc = payload && payload.service;
          if (svc && typeof svc.terminal === "boolean") guarded("terminal", () => termReload(svc.terminal));
        }, TERM_RELOAD_MS - age);
      }
      return false;
    }
    if (source) source.close();
    if (tm.stop) tm.stop();
    window.location.reload();
    return true;
  }
  async function termBoot() {
    termPhase("loading");
    try {
      await termFiles();
      // The terminal is made and measured on the running layout: the screen shown, the words' strip gone.
      tm.el.classList.remove("is-bare");
      show(tm.strip, false);
      if (!tm.term) {
        // the cells are measured once the type is there (measured in a fallback font, the first size
        // was two rows short [seen 2026-11-30])
        const cs = getComputedStyle(tm.el);
        try { await document.fonts.load(cs.fontSize + " " + cs.fontFamily); } catch (err) { /* measured as it is */ }
        termMake();
      }
    } catch (err) {
      termPhase("broken");
      return;
    }
    // The size posted is the running layout's, where the words' strip is gone: so the fit is measured
    // without it, and the program starts at the size it then keeps (before, each start was one row short
    // and resized a moment later [seen 2026-11-30]).
    termFit(true);
    termDraw();
    await termPostSize();
    termOpen();
  }

  function termMake() {
    const cs = getComputedStyle(tm.el);
    const term = new window.Terminal({
      fontFamily: cs.fontFamily, fontSize: parseFloat(cs.fontSize) || 18, lineHeight: TERM_LINE_HEIGHT,
      cursorBlink: false, scrollback: 5000, theme: termTheme(),
      linkHandler: { activate: () => {}, allowNonHttpProtocols: false },   // a link is never opened
    });
    const fit = new window.FitAddon.FitAddon();
    term.loadAddon(fit);
    term.open(tm.screen);
    term.attachCustomKeyEventHandler(termKey);
    term.onData(termData);              // onBinary is never forwarded: the program's keyboard takes text
    tm.term = term;
    tm.fit = fit;
    new ResizeObserver(() => termFitSoon()).observe(tm.screen);
  }

  // ---- colors: tokens, read through the probes' computed color (never getPropertyValue)
  function termHex(css) {
    const m = /^rgba?\(\s*(\d+)[\s,]+(\d+)[\s,]+(\d+)(?:\s*[,/]\s*([\d.]+)(%?))?\s*\)$/.exec(css || "");
    if (!m) return null;
    const two = (n) => Math.max(0, Math.min(255, Math.round(n))).toString(16).padStart(2, "0");
    const a = m[4] === undefined ? 1 : parseFloat(m[4]) / (m[5] ? 100 : 1);
    return "#" + two(+m[1]) + two(+m[2]) + two(+m[3]) + (a < 1 ? two(a * 255) : "");
  }
  function termTheme() {
    const theme = {};
    for (const p of tm.probes.children) {
      const c = termHex(getComputedStyle(p).color);
      if (c && p.dataset.c) theme[p.dataset.c] = c;
    }
    return theme;
  }
  function termRecolor() {
    if (tm.term) tm.term.options.theme = termTheme();
  }

  // ---- the fit: the region's size in cells, posted when it changed; a hidden region posts nothing
  function termFitSoon() {
    if (tm.fitTimer !== null) return;
    tm.fitTimer = setTimeout(() => { tm.fitTimer = null; termFit(false); }, Math.max(0, tm.fitAt + TERM_FIT_MS - Date.now()));
  }
  function termFit(first) {
    tm.fitAt = Date.now();
    if (!tm.term || !tm.fit || tm.screen.clientWidth === 0 || tm.screen.clientHeight === 0) return;
    const d = tm.fit.proposeDimensions();
    if (!d || !num(d.cols) || !num(d.rows)) return;
    const cols = Math.max(TERM_COLS[0], Math.min(TERM_COLS[1], d.cols));
    const rows = Math.max(TERM_ROWS[0], Math.min(TERM_ROWS[1], d.rows));
    if (cols !== tm.term.cols || rows !== tm.term.rows) tm.term.resize(cols, rows);
    if (!first && termState() === "running") termPostSize();   // outside "running" the strip takes rows: not the program's size
  }
  function termMayAsk() {             // a page that is locked out, or was told "taken", asks nothing by itself
    return tm.phase === "loading" || tm.phase === "status";
  }
  async function termPostSize() {
    if (!tm.term || !termMayAsk()) return;
    if (tm.sizing) { tm.sizeAgain = true; return; }
    const want = [tm.term.cols, tm.term.rows];
    if (tm.posted && tm.posted[0] === want[0] && tm.posted[1] === want[1]) return;
    tm.sizing = true;
    try {
      const r = await request("/api/terminal/size", { cols: want[0], rows: want[1] });
      if (r.status === 200) tm.posted = want;
    } catch (err) { /* no answer: the next fit posts again */ }
    tm.sizing = false;
    if (tm.sizeAgain) { tm.sizeAgain = false; termPostSize(); }
  }

  // ---- the stream
  function termOpen() {
    if (tm.stop) tm.stop();
    tm.stop = openPrivateStream("/api/terminal/out", termEvent, TERM_RETRY_MS, { answer: termAnswer, lost: termLost });
  }
  function termAnswer(status) {
    if (status === 403) {               // not the dashboard's window (or its key is gone): asked again now and then
      termPhase(tm.keyless ? "keyless" : "locked");
      return TERM_LOCKED_MS;
    }
    return null;
  }
  function termLost() {               // the connection ended: what was waiting is not sent into a new run
    termDrop();
  }
  function termDrop() {               // what was waiting is not sent, and the next keys start a new count of failures
    tm.queue = "";
    tm.fails = 0;
  }
  function termEvent(data, event) {
    if (event === "status") {
      let s = null;
      try { s = JSON.parse(data); } catch (err) { return; }
      if (s && typeof s === "object") termStatus(s);
    } else if (event === "reset") {
      let r = null;
      try { r = JSON.parse(data); } catch (err) { r = null; }
      tm.gen += 1;
      tm.replaying = true;
      tm.cut = !!(r && r.cut === true);
      termDrop();
      // The reset goes in the stream's own order: bytes written before it may still wait in xterm.js's
      // write queue, and term.reset() at once (it leaves that queue) let them draw after the reset, over the
      // replay [seen 2026-11-30, test_page_terminal.NewRun.test_f5]. ESC c, a full reset, is read where it stands
      // and calls the same reset(): the screen, the scrollback and every mode.
      if (tm.term) tm.term.write(TERM_RIS);
    } else if (event === "out") {
      if (!tm.term) return;
      let bin = "";
      try { bin = atob(data); } catch (err) { return; }
      const bytes = new Uint8Array(bin.length);
      for (let i = 0; i < bin.length; i++) bytes[i] = bin.charCodeAt(i);
      tm.term.write(bytes);
    } else if (event === "live") {
      const gen = tm.gen, cut = tm.cut;
      const drawn = () => {
        if (gen !== tm.gen) return;      // a newer reset came first: its own live ends its replay
        tm.replaying = false;
        tm.cut = false;
        if (cut && tm.status && tm.status.state === "running") termData("\x0c");   // Claude Code redraws its screen
      };
      if (tm.term) tm.term.write(new Uint8Array(0), drawn); else drawn();
    } else if (event === "taken") {
      if (tm.stop) tm.stop();
      tm.stop = null;
      termDrop();
      tm.posted = null;                 // the other page posted its own size: taken back, this one posts again
      termPhase("taken");
    }
  }
  function termStatus(s) {
    tm.status = s;
    if (tm.term && num(s.scrollback) && s.scrollback >= 0 && tm.term.options.scrollback !== s.scrollback) {
      tm.term.options.scrollback = Math.min(100000, Math.round(s.scrollback));
    }
    // Where the service stands in the keys' numbers. The stream carries a status behind the program's output,
    // and each key's answer comes on a request of its own, so a status can be older than the last answer.
    // Within one run the number only goes up: taken back by one, the next key would carry the number the
    // service took last, which it answers 200 and does not write (review T103, F1 [seen]). A new run (a
    // running state with another since_ms) starts from the status's number, 0 at each start.
    if (num(s.in_seq) && s.in_seq >= 0) {
      const run = s.state === "running" && num(s.since_ms) ? s.since_ms : null;
      if (run !== null && run !== tm.seqRun) { tm.seqRun = run; tm.seq = s.in_seq; }
      else if (!tm.sending && s.in_seq > tm.seq) tm.seq = s.in_seq;
    }
    if (s.state !== "running" && s.state !== "starting") termDrop();
    termPhase("status");
    if (s.state === "running") { termFit(false); termPump(); }
  }

  // ---- input: onData's text, one request at a time, in order
  function termData(d) {
    if (tm.replaying || tm.phase !== "status" || !tm.status) return;    // a replay types nothing
    if (tm.status.state !== "running" && tm.status.state !== "starting") return;
    tm.queue += d;
    termPump();
  }
  function termPiece() {
    let n = Math.min(tm.queue.length, TERM_PIECE);
    if (n < tm.queue.length) {
      const c = tm.queue.charCodeAt(n - 1);
      if (c >= 0xD800 && c <= 0xDBFF) n -= 1;    // never split a surrogate pair
    }
    const piece = tm.queue.slice(0, n);
    tm.queue = tm.queue.slice(n);
    return typeof piece.toWellFormed === "function" ? piece.toWellFormed() : piece;
  }
  async function termPump() {
    if (tm.sending || !tm.queue || tm.replaying || !tm.status || tm.status.state !== "running") return;
    tm.sending = true;
    const piece = termPiece();
    const run = tm.seqRun;              // the run the piece was typed for
    let seq = tm.seq + 1;
    for (;;) {
      let res = null;
      try { res = await request("/api/terminal/in", { seq: seq, d: piece }); } catch (err) { res = null; }
      const a = res && res.answer;
      if (tm.seqRun !== run) { tm.fails = 0; break; }   // a new run began meanwhile: its numbers are its own, and the piece is not typed into it
      if (res && res.status === 200 && a && a.ok === true) { tm.seq = seq; tm.fails = 0; break; }
      tm.fails += 1;
      if (res && res.status === 409 && a && num(a.expected) && a.expected >= 1) seq = a.expected;
      if (tm.fails >= TERM_FAILS) {
        tm.fails = 0;
        tm.queue = "";
        toast("Not typed: the dashboard service did not take the keys. What was waiting was dropped.");
        break;
      }
      if (!tm.status || tm.status.state !== "running") { termDrop(); break; }   // the program is gone: drop it
      await new Promise((ok) => setTimeout(ok, res && res.status === 409 ? 0 : 150 * tm.fails));
    }
    tm.sending = false;
    termPump();
  }

  // ---- keys
  const plainKey = (e) => !e.ctrlKey && !e.altKey && !e.metaKey;
  function termKey(e) {               // xterm.js asks before it handles a key: false leaves the key alone
    if (e.key === "Enter" && e.shiftKey && plainKey(e)) {
      if (e.type === "keydown") { e.preventDefault(); termData("\n"); }   // a new line, what Ctrl+J sends
      return false;
    }
    if (e.key === "F11") return false;                                    // the window's own
    const ctrlOnly = e.ctrlKey && !e.altKey && !e.metaKey && !e.shiftKey;
    if (ctrlOnly && (e.key === "c" || e.key === "C")) return !tm.term.hasSelection();   // a selection: the browser copies
    if (ctrlOnly && (e.key === "v" || e.key === "V")) return false;      // the browser's own paste event
    return true;
  }
  function termChoiceKey(e) {         // outside "running" each choice is a key too (the region holds the keyboard)
    if (e.type !== "keydown" || !plainKey(e) || e.shiftKey && e.key === "Enter") return;
    const key = e.key === "Enter" ? "Enter" : e.key.length === 1 ? e.key.toUpperCase() : null;
    const c = termChoices().find((x) => x[0] === key);
    if (!c) return;
    e.preventDefault();
    e.stopPropagation();
    termAct(c[2]);
  }
  async function termAct(what) {
    if (tm.acting) return;
    tm.acting = true;
    try {
      if (what === "files") await termBoot();
      else if (what === "take") await termBoot();   // as at the start: the size posted (forgotten at `taken`), then the stream
      else if (what === "new" || what === "resume") {
        const r = await request("/api/terminal/start", { resume: what === "resume" });
        if (r.status !== 200 && r.status !== 409) toast("Not taken (" + r.status + "): Claude was not started.");
      }
    } catch (err) {
      toast("Not taken: the dashboard service did not answer.");
    } finally {
      tm.acting = false;
    }
  }

  // ---- the panel's face
  function termState() {              // the row of the states table the panel is in
    if (tm.phase !== "status") return tm.phase;
    const s = tm.status, st = s && s.state;
    if (st === "idle") return s.interrupted === true ? "interrupted" : "idle";
    return ["starting", "running", "exited", "failed", "missing"].includes(st) ? st : "idle";
  }
  function termChoices() {
    const k = termState();
    const list = TERM_CHOICES[k] || [];
    return k === "exited" && !(tm.status && tm.status.resumable === true) ? list.slice(0, 1) : list;
  }
  function termPhase(p) {
    tm.phase = p;
    guarded("terminal", termDraw);
    if (sp.dlg.open) guarded("settings", writeSetTerm);   // locked out or not: the switch's help line names where Claude runs
  }
  function termDraw() {
    const k = termState(), s = tm.status || {};
    const running = k === "running";
    const mark = running ? "check" : "dot";
    if (tm.mark.dataset.icon !== mark) {
      tm.mark.dataset.icon = mark;
      tm.mark.replaceChildren(icon(mark));
      tm.mark.classList.toggle("is-on", running);
    }
    show(tm.end, k === "running" || k === "starting");
    tm.el.classList.toggle("is-idle", !running);
    tm.el.classList.toggle("is-bare", ["loading", "broken", "replay", "locked", "keyless"].includes(k));
    show(tm.strip, !running);
    let words = TERM_WORDS[k] || "";
    if (k === "exited") words = "Claude ended (code " + (num(s.exit_code) ? s.exit_code : "?") + ").";
    setText(tm.words, words);
    const why = (k === "failed" || k === "missing") && typeof s.why === "string" ? s.why : "";
    setText(tm.why, why);
    show(tm.why, !!why);
    show(tm.install, k === "missing");
    const choices = termChoices();
    const sig = JSON.stringify(choices);
    if (sig !== tm.drawn) {
      tm.drawn = sig;
      tm.choices.replaceChildren(...choices.map((c) => {
        const b = h("button", "pbtn term__choice", h("span", "term__key", c[0]), ": " + c[1]);
        b.type = "button";
        b.addEventListener("click", (e) => { if (e.detail <= 1) termAct(c[2]); });
        return b;
      }));
    }
    termHint();
  }
  /* Where the keyboard is, and the caution: the window holds it, the status says `caution`, the game
     runs and the strip names a ship (whether the game reads the stick without the focus is not known
     for 4.10). */
  function termHint() {
    if (!TERM_ON) return;
    const win = document.hasFocus();
    const here = win && tm.el.contains(document.activeElement);
    setText(tm.hint, here ? "Typing here" : win ? "Click to type" : "Alt+Tab here to type");
    const p = payload || {}, svc = p.service || {};
    const strip = p.board && p.board.strip, ship = strip && strip.ship;
    const shipNamed = !!(ship && ship.icon === "ship" && typeof ship.text === "string" && ship.text && ship.text !== "No ship");
    const caution = win && !!tm.status && tm.status.caution === true && svc.game_running === true && shipNamed;
    show(tm.caution, caution);
    tm.caution.parentNode.classList.toggle("is-caution", caution);
  }
  function termFree() {               // nothing else on the page holds the keyboard (the name box, the settings pop-up)
    const a = document.activeElement;
    return (!a || a === document.body || a === document.documentElement) && !(sp.dlg && sp.dlg.open);
  }
  function termFocus() {
    if (tm.term && tm.phase === "status") tm.term.focus();
    else tm.el.focus({ preventScroll: true });
  }
  function termWire() {
    if (!TERM_ON) return;
    tm.el.addEventListener("keydown", termChoiceKey, true);
    /* xterm.js maps the pointer in screen pixels onto cells in layout pixels, so in a frame not drawn at
       full size (a 4K tab's zoom of 1.5, a forced layout drawn smaller) a drag selects other text than
       the text under it [seen 2026-11-30: "GRA" for "READY" at 0.5625, nothing at 1.5]. A wrong
       selection is worse than none: there the pointer selects nothing, and a press only gives the
       terminal the keyboard. (A design question for the lead: the stage brief, test 13.) */
    tm.screen.addEventListener("mousedown", (e) => {
      if (Math.abs(drawnScale() - 1) < 0.01) return;
      e.preventDefault();
      e.stopPropagation();
      termFocus();
    }, true);
    tm.el.addEventListener("click", (e) => {
      if (e.target.closest && e.target.closest("button")) return;
      if (!tm.el.contains(document.activeElement) || document.activeElement === tm.el) termFocus();
    });
    tm.end.addEventListener("click", async (e) => {
      if (e.detail > 1) return;
      try { await request("/api/terminal/stop", {}); } catch (err) { toast("Not taken: the dashboard service did not answer."); }
    });
    window.addEventListener("focus", () => { if (termFree()) termFocus(); termHint(); });
    window.addEventListener("blur", termHint);
    document.addEventListener("focusin", termHint);
    document.addEventListener("focusout", () => setTimeout(termHint, 0));
    // the looks: a new /theme.css loaded (a new revision), and the scheme under "System"
    document.addEventListener("load", (e) => {
      const t = e.target;
      if (t && t.tagName === "LINK" && (t.getAttribute("href") || "").startsWith("/theme.css")) setTimeout(() => guarded("terminal", termRecolor), 0);
    }, true);
    const scheme = window.matchMedia ? window.matchMedia("(prefers-color-scheme: dark)") : null;
    if (scheme && scheme.addEventListener) scheme.addEventListener("change", () => guarded("terminal", termRecolor));
  }
  function termSummary() {            // for the page's own tests: no text typed or shown
    return { phase: tm.phase, state: termState(), cols: tm.term ? tm.term.cols : null, rows: tm.term ? tm.term.rows : null,
             posted: tm.posted ? tm.posted.slice() : null, seq: tm.seq, replaying: tm.replaying, sending: tm.sending,
             wraps: termWraps() };
  }
  function termWraps() {              // each row on the screen: is it the soft-wrapped rest of the row above (xterm.js's isWrapped)
    if (!tm.term) return null;
    const b = tm.term.buffer.active, out = [];
    for (let y = 0; y < tm.term.rows; y++) {
      const line = b.getLine(b.viewportY + y);
      out.push(!!(line && line.isWrapped));
    }
    return out;
  }

  /* Every lead in the view, in the page's order (plan T390, TY-R10): its classes without `lead`, its
     role, its text, its computed size in px, the lines it is drawn on, whether it is cut and marked,
     and whether it is drawn (fitText()'s test: a lead in a dropped block has no box, and its `cut` says nothing). */
  function leadsSummary() {
    return Array.from(ui.host.querySelectorAll(".lead")).map((n) => ({
      cls: Array.from(n.classList).filter((c) => c !== "lead").join(" "), role: n.dataset.lead || null,
      text: n.textContent, size: parseFloat(getComputedStyle(n).fontSize), lines: +n.dataset.lines || null,
      cut: n.dataset.cutText !== undefined, drawn: !!n.offsetParent }));
  }

  // For the page's own tests: the names it can draw. Not a way in: nothing here changes anything.
  window.scdash = Object.freeze({ post: post, openPrivateStream: openPrivateStream, views: Object.freeze(Object.keys(RENDERERS)),
                                  rig: () => (rig.api ? rig.api.summary() : null), term: termSummary,
                                  rigChoose: rigChoose,   // the rig layout's rule (pure), for its test
                                  leads: leadsSummary,    // plan T390 (TY-R10): every lead in the view, as fitText() left it
                                  openContracts: ctOpenTable,   // CB2 B1: the contract table's one opening function, given a view filter (B2 calls it from Combat)
                                  // stage P4b (NP-R47): the table component drawn from a spec, detached from the page
                                  otab: (spec, rows, st) => { const tb = otabTable(spec, rows, Object.assign({ sort: null, draft: [], refused: null }, st), {},
                                    { tick() {}, quality() {}, sort() {} }); return h("div", "otab", tb.heads, tb.rows); } });

  guarded("terminal", termWire);            // stage 4b-D: before the first message, the ticket first of all
  guarded("terminal", () => { termStart().catch((err) => guarded("terminal", () => { throw err; })); });
  wire();
  guarded("page", writeFitNote);            // the served data-orient's words, before any message
  window.addEventListener("resize", () => guarded("page", writeFitNote));
  connect();
  tick();
})();
