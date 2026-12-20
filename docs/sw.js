const CACHE = "lira-studio-v4";
const CORE = [
  "./",
  "./index.html",
  "./assets.js",
  "./manifest.webmanifest",
  "./icon-192.png",
  "./icon-512.png",
];

self.addEventListener("install", (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    // Установка не должна ждать зависший файл дольше 5 секунд.
    await Promise.race([
      Promise.allSettled(CORE.map(async (url) => {
        const response = await fetch(url, { cache: "reload" });
        if (response.ok) await cache.put(url, response);
      })),
      new Promise((resolve) => setTimeout(resolve, 5000)),
    ]);
    await self.skipWaiting();
  })());
});

self.addEventListener("activate", (event) => {
  event.waitUntil((async () => {
    const keys = await caches.keys();
    await Promise.all(keys.filter((key) => key !== CACHE).map((key) => caches.delete(key)));
    await self.clients.claim();
  })());
});

self.addEventListener("fetch", (event) => {
  const request = event.request;
  if (request.method !== "GET") return;

  const url = new URL(request.url);
  if (url.origin !== self.location.origin) return;

  const isFresh = request.mode === "navigate"
    || url.pathname.endsWith("/assets.js")
    || url.pathname.endsWith("/index.html");

  if (isFresh) {
    event.respondWith((async () => {
      try {
        const response = await fetch(request, { cache: "no-cache" });
        const cache = await caches.open(CACHE);
        cache.put(request, response.clone());
        return response;
      } catch (e) {
        return (await caches.match(request, { ignoreSearch: true }))
          || (await caches.match("./index.html"))
          || Response.error();
      }
    })());
    return;
  }

  event.respondWith((async () => {
    const cached = await caches.match(request, { ignoreSearch: true });
    return cached || fetch(request);
  })());
});
