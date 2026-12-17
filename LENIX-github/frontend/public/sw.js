// Guarda só a interface. Dados da empresa nunca ficam em cache: ou vêm do servidor, ou a tela avisa que está sem conexão.
const V = "lenix-v1";
self.addEventListener("install", e => { e.waitUntil(caches.open(V).then(c => c.addAll(["/", "/icone.svg"]))); self.skipWaiting(); });
self.addEventListener("activate", e => e.waitUntil(caches.keys().then(k => Promise.all(k.filter(x => x !== V).map(x => caches.delete(x)))).then(() => self.clients.claim())));
self.addEventListener("fetch", e => {
  const u = new URL(e.request.url);
  if (e.request.method !== "GET" || u.origin !== location.origin || u.pathname.startsWith("/api/") || u.pathname.startsWith("/midia/")) return;
  if (u.pathname.startsWith("/assets/")) e.respondWith(caches.match(e.request).then(r => r || fetch(e.request).then(n => { if (n.ok) { const c = n.clone(); caches.open(V).then(x => x.put(e.request, c)); } return n; })));
  else if (e.request.mode === "navigate") e.respondWith(fetch(e.request).then(n => { if (n.ok) { const c = n.clone(); caches.open(V).then(x => x.put("/", c)); } return n; }).catch(() => caches.match("/")));
});
