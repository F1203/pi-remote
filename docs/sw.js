// Primero la red (para recibir siempre la última versión) y, sin internet, la copia guardada:
// la app tiene que abrir igual porque el control va por Bluetooth, no por la red.
const CACHE = 'pi-remote-v22';
const FILES = ['./', 'index.html', 'tele.html', 'manifest-tele.webmanifest', 'manifest.webmanifest', 'icon-192.png', 'icon-512.png'];

self.addEventListener('install', (ev) => {
  ev.waitUntil(caches.open(CACHE).then((c) => c.addAll(FILES.map((f) => new Request(f, { cache: 'reload' })))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', (ev) => {
  ev.waitUntil(caches.keys()
    .then((keys) => Promise.all(keys.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener('fetch', (ev) => {
  if (ev.request.method !== 'GET') return;
  // no-cache: GitHub Pages deja guardar la página 10 minutos y, tras un cambio, se abría la vieja
  const propia = new URL(ev.request.url).origin === location.origin;
  ev.respondWith((propia ? fetch(ev.request.url, { cache: 'no-cache' }) : fetch(ev.request)).then((res) => {
    const copy = res.clone();
    caches.open(CACHE).then((c) => c.put(ev.request, copy));
    return res;
  }).catch(() => caches.match(ev.request, { ignoreSearch: true })));
});
