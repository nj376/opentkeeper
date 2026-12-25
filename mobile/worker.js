// Lets the page open without network. Always the network first, so updates show at once.
const CACHE = "opentkeeper";

self.addEventListener("fetch", (event) => {
  const { request } = event;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== location.origin) return; // Dropbox is never cached
  const key = url.origin + url.pathname; // without the sign-in code that may follow
  event.respondWith((async () => {
    const cache = await caches.open(CACHE);
    try {
      const response = await fetch(request);
      if (response.ok) await cache.put(key, response.clone());
      return response;
    } catch (error) {
      const kept = await cache.match(key);
      if (kept) return kept;
      throw error;
    }
  })());
});
self.addEventListener("activate", (event) => event.waitUntil(clients.claim()));
