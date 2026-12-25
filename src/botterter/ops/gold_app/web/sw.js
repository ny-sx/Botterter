// The app's service worker: it keeps the pages for when the PC cannot be reached, and shows the notifications.
// The figures (/api/) are never kept here: the live screen keeps its last state itself and says how old it is.
const CACHE = "gold-app";
const SHELL = ["/", "/app.css", "/app.js", "/ui.js", "/md.js", "/net.js", "/act.js", "/charts.js", "/live.js",
  "/results.js", "/strategy.js", "/lane.js", "/research.js", "/inbox.js", "/settings.js", "/manifest.webmanifest",
  "/icon-180.png", "/icon-192.png", "/icon-512.png"];
const PATIENCE_MS = 4000;                             // then the kept page is shown,
const SILENT_MS = 20000;                              // and for so long the other files are not asked for either
let silentSince = -SILENT_MS;

self.addEventListener("install", (e) => e.waitUntil(
  caches.open(CACHE).then((c) => c.addAll(SHELL)).then(() => self.skipWaiting())));
self.addEventListener("activate", (e) => e.waitUntil(self.clients.claim()));

async function page(request) {
  const cache = await caches.open(CACHE);
  const kept = await cache.match(request, {ignoreSearch: true});
  if (kept && performance.now() - silentSince < SILENT_MS) return kept;
  try {
    // by its address: a request to open a page cannot be repeated with options of our own
    const r = await fetch(request.url, {credentials: "same-origin", cache: "no-cache",
      signal: AbortSignal.timeout(kept ? PATIENCE_MS : 20000)});
    if (r.ok) {
      await cache.put(request.url, r.clone());
      return r;
    }
    return kept ?? r;                                 // Tailscale's own error page while ops is down
  } catch (e) {
    silentSince = performance.now();
    if (kept) return kept;
    throw e;
  }
}

self.addEventListener("fetch", (e) => {
  const url = new URL(e.request.url);
  if (e.request.method === "GET" && url.origin === self.location.origin && !url.pathname.startsWith("/api/")) {
    e.respondWith(page(e.request));
  }
});

self.addEventListener("push", (e) => {
  const n = e.data?.json()?.notification ?? {};
  const count = Number(n.app_badge ?? 0);
  e.waitUntil(Promise.all([
    self.registration.showNotification(n.title || "GOLD EA", {body: n.body, lang: "ja", icon: "/icon-192.png",
      data: {url: n.navigate}}),
    count ? self.navigator.setAppBadge?.(count) : self.navigator.clearAppBadge?.()]));
});

async function open(address) {
  const url = new URL(address ?? "/", self.location.origin);
  if (url.origin !== self.location.origin) return;
  const [shown] = await self.clients.matchAll({type: "window", includeUncontrolled: true});
  if (!shown) {
    await self.clients.openWindow(url.href);
    return;
  }
  await shown.focus();
  shown.postMessage({go: url.hash || "#/live"});
}

self.addEventListener("notificationclick", (e) => {
  e.notification.close();
  e.waitUntil(open(e.notification.data?.url));
});
