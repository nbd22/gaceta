// La Gaceta — funciona sin conexión: la interfaz se guarda en el móvil y la edición se descarga cuando hay red.
const VERSION = "gaceta-v3";
const BASE = ["./", "index.html", "manifest.webmanifest", "iconos/icono-192.png", "iconos/apple-touch-icon.png",
  "fonts/playfair-display-latin-400-normal.woff2", "fonts/playfair-display-latin-700-normal.woff2",
  "fonts/playfair-display-latin-900-normal.woff2", "fonts/playfair-display-latin-400-italic.woff2",
  "fonts/playfair-display-latin-700-italic.woff2", "fonts/source-serif-4-latin-400-normal.woff2",
  "fonts/source-serif-4-latin-600-normal.woff2", "fonts/source-serif-4-latin-700-normal.woff2",
  "fonts/source-serif-4-latin-400-italic.woff2", "fonts/archivo-latin-wdth-normal.woff2",
  "fonts/courier-prime-latin-400-normal.woff2", "fonts/courier-prime-latin-700-normal.woff2"];

self.addEventListener("install", e => {
  e.waitUntil(caches.open(VERSION).then(c => c.addAll(BASE)).then(() => self.skipWaiting()));
});
self.addEventListener("activate", e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== VERSION && k !== "gaceta-datos").map(k => caches.delete(k))))
    .then(() => self.clients.claim()));
});
self.addEventListener("fetch", e => {
  const url = new URL(e.request.url);
  if (e.request.method !== "GET" || url.origin !== location.origin) return;   // fotos de los medios: directo
  if (url.pathname.endsWith(".json")) {
    // Edición: siempre la más nueva; si no hay red, la última guardada
    e.respondWith(fetch(e.request).then(r => {
      if (r.ok) { const copia = r.clone(); caches.open("gaceta-datos").then(c => c.put(url.pathname, copia)); }
      return r;
    }).catch(() => caches.open("gaceta-datos").then(c => c.match(url.pathname)).then(r => r || Response.error())));
    return;
  }
  if (e.request.mode === "navigate") {
    // La página: red primero (para recibir mejoras), caché si no hay conexión
    e.respondWith(fetch(e.request).then(r => { const c = r.clone(); caches.open(VERSION).then(k => k.put("index.html", c)); return r; })
      .catch(() => caches.match("index.html")));
    return;
  }
  e.respondWith(caches.match(e.request).then(r => r || fetch(e.request)));
});
