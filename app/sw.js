/* nAIhual · funciona sin señal: guarda la app y sus datos la primera vez y los usa si no hay conexión.
   Con conexión, siempre trae lo más nuevo (primero la red; si en 4 segundos no llega, lo guardado). Subí VERSION en cada versión. */
var VERSION = 'naihual-5.16';
var FILES = ['./index.html', './manifest.webmanifest', './icon-192.png', './icon-512.png',
  './data/config.js', './data/lugares.js', './data/esquinas.js', './data/calles.js', './data/calles-referencia.js', './data/logros.js', './data/formas.js', './data/fuentes.js', './data/libretas.js', './data/cerebro.js', './data/playlists.js', './data/referencias.js', './data/guias.js',
  './fonts/sora-latin-700-normal.woff2', './fonts/sora-latin-800-normal.woff2', './fonts/inter-latin-400-normal.woff2', './fonts/inter-latin-700-normal.woff2', './fonts/ibm-plex-mono-latin-500-normal.woff2'];
// Una copia del HTML tanto para la raíz como para index.html con o sin parámetros.
const home = new URL('./index.html', self.registration.scope).href;
const assets = new Set(FILES.map(file => new URL(file, self.registration.scope).href));
self.addEventListener('install', event => {
  event.waitUntil(caches.open(VERSION)
    .then(cache => cache.addAll([...assets].map(url => new Request(url, {cache:'reload'}))))
    .then(() => self.skipWaiting()));
});
self.addEventListener('activate', event => {
  event.waitUntil(caches.keys().then(keys => Promise.all(
    keys.filter(key => /^naihual-\d+\.\d+$/.test(key) && key !== VERSION).map(key => caches.delete(key))
  )).then(() => self.clients.claim()));
});
self.addEventListener('fetch', event => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== 'GET' || url.origin !== location.origin) return;
  url.search = '';
  const key = url.href === self.registration.scope ? home : url.href;
  if (!assets.has(key)) return;
  // Solo el paquete de la app. No se guardan respuestas del buzón ni datos privados.
  const cached = caches.open(VERSION).then(cache => cache.match(key));
  const update = fetch(request).then(async response => {
    if (!response.ok) return (await cached) || response;
    const copy = response.clone();
    await caches.open(VERSION).then(cache => cache.put(key,copy)).catch(() => {});
    return response;
  }).catch(async () => (await cached) || Response.error());
  event.waitUntil(update.then(() => {}));
  event.respondWith(Promise.race([
    update,
    new Promise(resolve => setTimeout(resolve,4000)).then(async () => (await cached) || update)
  ]));
});
