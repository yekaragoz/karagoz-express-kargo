const CACHE_NAME = "karagoz-express-pwa-v10";
const STATIC_ASSETS = [
  "/static/style.css?v=10",
  "/static/app.js?v=10",
  "/static/desktop_pages.js?v=10",
  "/manifest.json",
  "/logo.png",
  "/assets/banner_dark.png",
  "/assets/banner_light.png",
  "/assets/hero_truck.png",
  "/assets/illus_route.png",
  "/assets/illus_package.png",
  "/assets/turkey_provinces.geojson",
];

self.addEventListener("install", (e) => {
  e.waitUntil(caches.open(CACHE_NAME).then((c) => c.addAll(STATIC_ASSETS)).catch(() => {}));
  self.skipWaiting();
});

self.addEventListener("activate", (e) => {
  e.waitUntil(
    caches.keys().then((ks) => Promise.all(ks.filter((k) => k !== CACHE_NAME).map((k) => caches.delete(k))))
  );
  self.clients.claim();
});

self.addEventListener("fetch", (e) => {
  const u = new URL(e.request.url);
  if (u.pathname.startsWith("/api/") || e.request.method !== "GET") return;

  // Ana HTML (/) her zaman Network-First: yeni sürüm anında gelir, çevrimdışında önbellekten açılır
  if (u.pathname === "/" || e.request.mode === "navigate") {
    e.respondWith(
      fetch(e.request, { cache: "no-store" })
        .then((r) => {
          if (r.ok) {
            const c = r.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(e.request, c)).catch(() => {});
          }
          return r;
        })
        .catch(() => caches.match(e.request))
    );
    return;
  }

  // Görseller ve GeoJSON için Cache-First (0ms açılış)
  if (u.pathname.startsWith("/assets/") || u.pathname === "/logo.png") {
    e.respondWith(
      caches.match(e.request).then(
        (cached) =>
          cached ||
          fetch(e.request).then((r) => {
            if (r.ok) {
              const c = r.clone();
              caches.open(CACHE_NAME).then((cache) => cache.put(e.request, c)).catch(() => {});
            }
            return r;
          })
      )
    );
    return;
  }

  // Versiyonlu /static/* dosyaları için Stale-While-Revalidate
  e.respondWith(
    caches.match(e.request).then((cached) => {
      const net = fetch(e.request)
        .then((r) => {
          if (r.ok) {
            const c = r.clone();
            caches.open(CACHE_NAME).then((cache) => cache.put(e.request, c)).catch(() => {});
          }
          return r;
        })
        .catch(() => cached);
      return cached || net;
    })
  );
});
