/* The pages when there is no network: docs/sw.js, made by tools/pages.py out of dashboard/web/alone/sw.js, on a web host alone
   (host.js asks for it there). Everything comes from the network first, and what came is kept; the kept copy is shown only
   when the network fails, so nobody stays on an old page. No page is named here by a hand, and none asks for more.

   The next line is what tells an open tab of a new version. It holds the hash of all the pages together, so a changed page is a
   changed worker: the browser takes the new one, and the page hears of it (controllerchange). */
const VERSION = "6dbaf0837489706e38a0592dca6ca632d97ed40c3e66e18099a030d5cc6eccc3";
const PAGES = ["./", "daylight/", "ores/", "blueprints/", "contracts/"];
const KEEP = "sc-alone-1";      // other sites of the same owner stand under the same address, and see each other's names

self.addEventListener("install", (e) => {
  self.skipWaiting();
  e.waitUntil(caches.open(KEEP).then((kept) => kept.addAll(PAGES.map((page) => new Request(page, { cache: "reload" })))));      // "reload": past the browser's own store
});

self.addEventListener("activate", (e) => { e.waitUntil(self.clients.claim()); });

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url), at = (url.origin + url.pathname).replace(/\/index\.html$/, "/");      // one copy a page, whatever stands behind its name
  if (e.request.method === "GET" && at.startsWith(self.registration.scope)) e.respondWith(answer(e, at));
});

async function answer(e, at) {
  try {
    const got = await fetch(e.request, { cache: "no-cache" });      // asks the host whether the browser's own copy still stands
    if (got.status === 200) {
      const copy = got.clone();
      e.waitUntil(caches.open(KEEP).then((kept) => kept.put(at, copy)).catch(() => 0));      // no room to keep it: it is shown all the same
    }
    return got;
  } catch (err) {
    const copy = await caches.match(at, { cacheName: KEEP });
    if (copy) return copy;
    throw err;      // never seen before: the browser's own words for a page it cannot reach
  }
}
