// The app's service worker: it keeps the pages for when the PC cannot be reached, and shows the notifications.
// The figures (/api/) are never kept here: the live screen keeps its last state itself and says how old it is.
const CACHE = "gold-app-{{version}}";                 // the pages of one version: an update comes whole or not at all
const SHELL = ["/", "/app.css", "/late.js", "/app.js", "/ui.js", "/md.js", "/net.js", "/act.js", "/charts.js",
  "/live.js", "/results.js", "/strategy.js", "/lane.js", "/research.js", "/weigh.js", "/inbox.js", "/settings.js",
  "/manifest.webmanifest", "/icon-180.png", "/icon-192.png", "/icon-512.png"];

self.addEventListener("install", (e) => {
  // The figures go past this worker where the browser can do that (Chrome): asked for each of them it was never at
  // rest, and a new one had to wait up to 5 minutes for its turn. Safari changes them between two requests.
  e.addRoutes?.({condition: {urlPattern: "/api/*"}, source: "network"});
  e.waitUntil(caches.open(CACHE).then((c) => c.addAll(SHELL.map((p) => new Request(p, {cache: "reload"}))))
    .then(() => self.skipWaiting()));
});
self.addEventListener("activate", (e) => e.waitUntil(caches.keys()
  .then((all) => Promise.all(all.filter((k) => k !== CACHE).map((k) => caches.delete(k))))
  .then(() => self.clients.claim())));

async function page(request) {
  const kept = await (await caches.open(CACHE)).match(request, {ignoreSearch: true});
  return kept ?? fetch(request);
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
