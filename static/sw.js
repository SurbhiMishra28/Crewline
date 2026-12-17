// App shell only. Anything under /api/ is never cached or intercepted.
// Network first so a deploy is visible on the next load; the cache is the offline fallback.
const VERSION = 'crewline-shell-v14';
const SHELL = ['/', '/js/theme.js', '/login.html', '/signup.html', '/app.html', '/css/app.css', '/js/common.js', '/js/landing.js', '/js/login.js', '/js/signup.js', '/js/app.js', '/js/chatbot.js',
  '/manifest.webmanifest', '/icons/icon.svg', '/icons/icon-192.png', '/icons/icon-512.png'];

self.addEventListener('install', e => {
  e.waitUntil(caches.open(VERSION).then(c => Promise.all(SHELL.map(u => c.add(new Request(u, { cache: 'reload' })).catch(() => null)))).then(() => self.skipWaiting()));
});
self.addEventListener('activate', e => {
  e.waitUntil(caches.keys().then(ks => Promise.all(ks.filter(k => k !== VERSION).map(k => caches.delete(k)))).then(() => self.clients.claim()));
});
self.addEventListener('fetch', e => {
  const u = new URL(e.request.url);
  if (e.request.method !== 'GET' || u.origin !== location.origin || u.pathname.startsWith('/api/') || u.pathname === '/sw.js') return;
  e.respondWith((async () => {
    const cache = await caches.open(VERSION);
    try {
      const net = await fetch(e.request);
      if (net.ok) cache.put(e.request, net.clone());
      return net;
    } catch (err) {
      const hit = await cache.match(e.request, { ignoreSearch: true });
      return hit || (e.request.mode === 'navigate' ? await cache.match('/app.html') : Response.error());
    }
  })());
});
