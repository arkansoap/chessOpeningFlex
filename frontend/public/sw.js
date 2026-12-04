/*
 * Service worker: makes the app installable and keeps its shell available
 * offline. Data always comes from the server: /api is never cached, so what
 * is on screen is never a stale copy of the repertoire, and nothing of it
 * stays on the device after signing out.
 */
const CACHE = "chessopeningflex-v3";
// Hashed build files never change under the same name.
const IMMUTABLE = /^\/(assets|icons)\//;
// The engine is left to the browser, which keeps it in its own HTTP cache. The page asks
// for the engine script by its plain address, then each engine thread asks for the same
// script with a `#…,worker` fragment, which is how it knows it is a thread. A cache
// ignores the fragment: served from here, a thread got the copy stored for the plain
// address, saw no fragment, took itself for a whole engine and started threads of its
// own, which did the same until the tab ran out of memory.
const ENGINE = /^\/stockfish\//;

self.addEventListener("install", () => self.skipWaiting());

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches
      .keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim())
  );
});

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== self.location.origin) return;
  // Served by Django, never by the app shell: the API, and the admin with its files.
  if (/^\/(api|admin|static)\//.test(url.pathname)) return;
  if (ENGINE.test(url.pathname)) return;

  if (request.mode === "navigate") {
    // Network first, so a new version shows up at once; the cached shell
    // only serves when the network is down.
    event.respondWith(
      fetch(request)
        .then((response) => {
          const copy = response.clone();
          caches.open(CACHE).then((cache) => cache.put("/", copy));
          return response;
        })
        .catch(() => caches.match("/").then((cached) => cached ?? Response.error()))
    );
    return;
  }

  if (IMMUTABLE.test(url.pathname)) {
    event.respondWith(
      caches.match(request).then(
        (cached) =>
          cached ??
          fetch(request).then((response) => {
            if (response.ok) {
              const copy = response.clone();
              caches.open(CACHE).then((cache) => cache.put(request, copy));
            }
            return response;
          })
      )
    );
  }
});
