// The phone page's helper ("service worker"): keeps the page on the phone so it opens with NO signal.
// It never keeps or answers anything under /api: the server's answers are always fetched live.
// fix batch 8 (P2-A): a new name, and the older saved copies are deleted when this helper takes over, so the older phone page (which
// the server now refuses) is not opened from the phone's saved copy again.
const CACHE = 'imi-phone-v2';

self.addEventListener('install', (event) => {
  event.waitUntil((async () => {
    const cache = await caches.open(CACHE);
    const res = await fetch('/phone', { cache: 'no-store' });
    await cache.put('/phone', res.clone());
    const html = await res.text();
    const assets = Array.from(new Set(html.match(/\/_next\/static\/[^"'\s)]+/g) || []));
    await Promise.all(assets.map((a) => fetch(a).then((r) => (r.ok ? cache.put(a, r) : null)).catch(() => null)));
    await self.skipWaiting();
  })());
});

self.addEventListener('activate', (event) => {
  event.waitUntil((async () => {
    for (const k of await caches.keys()) if (k.startsWith('imi-phone-') && k !== CACHE) await caches.delete(k);
    await self.clients.claim();
  })());
});

self.addEventListener('fetch', (event) => {
  const url = new URL(event.request.url);
  if (url.origin !== self.location.origin || event.request.method !== 'GET' || url.pathname.startsWith('/api/')) return;
  if (url.pathname.startsWith('/_next/static/')) {
    event.respondWith(caches.open(CACHE).then(async (c) => {
      const hit = await c.match(event.request);
      if (hit) return hit;
      const r = await fetch(event.request);
      if (r.ok) c.put(event.request, r.clone());
      return r;
    }));
    return;
  }
  if (event.request.mode === 'navigate' && url.pathname === '/phone') {
    event.respondWith(fetch(event.request).then((r) => {
      caches.open(CACHE).then((c) => c.put('/phone', r.clone()));
      return r;
    }).catch(() => caches.match('/phone')));
  }
});
