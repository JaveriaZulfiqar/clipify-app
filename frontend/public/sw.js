// Clipify service worker: makes the site installable and gives a fast, offline-tolerant app shell.
// It deliberately caches only the website's own files. API calls (Accept: application/json), sign-in and
// account-connect redirects, WebSockets and every non-GET request are left alone, so it can never serve
// stale data or break OAuth. Bump VERSION to drop old caches after a change to this file.
const VERSION = "v1";
const SHELL = `clipify-shell-${VERSION}`;
const ASSETS = `clipify-assets-${VERSION}`;
const PASS_THROUGH = [/^\/auth\//, /^\/accounts\//, /^\/ws\//, /^\/share\/view\//];

self.addEventListener("install", (event) => {
  event.waitUntil(
    caches.open(SHELL)
      .then((c) => c.addAll(["/", "/manifest.webmanifest", "/icons/icon-192.png"]))
      .catch(() => {})            // a failed precache must not block installing
      .then(() => self.skipWaiting()),
  );
});

self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k !== SHELL && k !== ASSETS).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

self.addEventListener("fetch", (event) => {
  const req = event.request;
  if (req.method !== "GET") return;
  const url = new URL(req.url);
  if (url.origin !== self.location.origin) return;
  if ((req.headers.get("accept") || "").includes("application/json")) return;   // API call
  if (PASS_THROUGH.some((re) => re.test(url.pathname))) return;

  if (req.mode === "navigate") {
    // Pages: the network first (so a new deploy shows at once), the saved shell if offline.
    event.respondWith(
      fetch(req)
        .then((res) => {
          if (res.ok && res.headers.get("content-type")?.includes("text/html")) {
            const copy = res.clone();
            caches.open(SHELL).then((c) => c.put("/", copy));
          }
          return res;
        })
        .catch(() => caches.match("/").then((hit) => hit || Response.error())),
    );
    return;
  }

  if (url.pathname.startsWith("/assets/") || url.pathname.startsWith("/icons/") || url.pathname.startsWith("/fonts/")) {
    // Built files have a hash in their name, so a saved copy is always the right one.
    event.respondWith(
      caches.open(ASSETS).then((cache) =>
        cache.match(req).then((hit) =>
          hit || fetch(req).then((res) => { if (res.ok) cache.put(req, res.clone()); return res; }),
        ),
      ),
    );
  }
});
