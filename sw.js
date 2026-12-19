// Cinquantino: keeps the app's own files on the phone, so a second visit downloads almost nothing.
// Only files of this site; requests to the map and route services are never touched.
const V = 'c50-v1', ZONE = 'c50-zone-v1';
const CORE = ['./', 'index.html', 'data.js', 'icon.svg', 'lib/leaflet.js', 'lib/leaflet.css', 'lib/maplibre-gl.js', 'lib/maplibre-gl.css', 'lib/leaflet-maplibre-gl.js', 'lib/jakarta-latin.woff2'];

self.addEventListener('install', e => { e.waitUntil(caches.open(V).then(c => c.addAll(CORE)).then(() => self.skipWaiting())); });
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== V && k !== ZONE).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});

// the newest copy when the network answers in time, the saved one otherwise (the app opens even with a weak signal)
async function fresh(req, cache, ms) {
  const c = await caches.open(cache);
  try {
    const r = await Promise.race([fetch(req), new Promise((_, no) => setTimeout(() => no(new Error('lento')), ms))]);
    if (r.ok) c.put(req, r.clone());
    return r;
  } catch (e) { const old = await c.match(req, { ignoreSearch: true }); if (old) return old; throw e; }
}
// the saved copy at once, updated in the background for next time
async function saved(req, cache, max) {
  const c = await caches.open(cache), old = await c.match(req);
  const upd = fetch(req).then(async r => {
    if (r.ok) { await c.put(req, r.clone()); if (max) { const ks = await c.keys(); for (const k of ks.slice(0, Math.max(0, ks.length - max))) c.delete(k); } }
    return r;
  });
  if (old) { upd.catch(() => {}); return old; }
  return upd;
}

self.addEventListener('fetch', e => {
  const req = e.request, u = new URL(req.url);
  if (req.method !== 'GET' || u.origin !== location.origin) return;
  const p = u.pathname;
  if (/statistiche/.test(p)) return;
  if (req.mode === 'navigate' || /\/(index\.html)?$/.test(p)) return e.respondWith(fresh(req, V, 4000));
  if (/\/zone\/t\/\d+_\d+\.json$|\/zone\/[A-Z]{2}-ids\.json$/.test(p)) return e.respondWith(saved(req, ZONE, 400)); // weekly data: at most 400 squares kept
  if (/\/lib\/|\/comuni\.json$|\/data\.js$|\/icon[\w-]*\.(svg|png)$/.test(p)) return e.respondWith(saved(req, V));
  e.respondWith(fresh(req, V, 6000)); // prices, parkings, route profile, the index of the squares: always the newest when possible
});
