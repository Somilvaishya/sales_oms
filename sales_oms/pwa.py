import frappe
from werkzeug.wrappers import Response

# The app shell and item photos are cached. Orders and the API always go to the server:
# offline order taking is out of scope.
SERVICE_WORKER = """
const CACHE = "oms-v2";
const OFFLINE = `<!doctype html><meta name="viewport" content="width=device-width,initial-scale=1">
<body style="font:18px system-ui;text-align:center;padding:20vh 16px">
<h2>No internet</h2><p>Orders need a connection to the server.</p>
<button style="font:inherit;padding:12px 24px" onclick="location.reload()">Try again</button>`;

async function precache() {
  const cache = await caches.open(CACHE);
  const page = await fetch("/oms", { cache: "no-store" });
  if (!page.ok) return;
  const html = await page.clone().text();
  await cache.put("/oms", page);
  await cache.addAll(html.match(/\\/assets\\/sales_oms\\/[^"]+/g) || []);
}

self.addEventListener("install", (event) => event.waitUntil(precache().then(() => self.skipWaiting())));
self.addEventListener("activate", (event) => {
  event.waitUntil(
    caches.keys()
      .then((keys) => Promise.all(keys.filter((k) => k.startsWith("oms-") && k !== CACHE).map((k) => caches.delete(k))))
      .then(() => self.clients.claim()),
  );
});

async function fromCache(request, refresh) {
  const cache = await caches.open(CACHE);
  const hit = await cache.match(request);
  if (hit && !refresh) return hit;
  const network = fetch(request).then((res) => {
    if (res.ok) cache.put(request, res.clone());
    return res;
  });
  if (!hit) return network;
  network.catch(() => {});
  return hit;
}

// Drop the files of earlier builds.
async function prune(cache, html) {
  for (const key of await cache.keys()) {
    const path = new URL(key.url).pathname;
    if (path.startsWith("/assets/sales_oms/oms/assets/") && !html.includes(path)) await cache.delete(key);
  }
}

// Newest page when online; the saved one, so the app still opens, when not.
async function page(request) {
  const cache = await caches.open(CACHE);
  try {
    const res = await fetch(request);
    if (res.ok) {
      cache.put("/oms", res.clone());
      res.clone().text().then((html) => prune(cache, html));
    }
    return res;
  } catch {
    return (await cache.match("/oms")) || new Response(OFFLINE, { headers: { "Content-Type": "text/html" } });
  }
}

self.addEventListener("fetch", (event) => {
  const request = event.request;
  const url = new URL(request.url);
  if (request.method !== "GET" || url.origin !== location.origin) return;
  if (request.mode === "navigate") {
    if (url.pathname.startsWith("/oms"))
      event.respondWith(page(request));
  } else if (url.pathname.startsWith("/assets/sales_oms/")) {
    event.respondWith(fromCache(request, false)); // file names change with every build
  } else if (url.pathname.startsWith("/files/")) {
    event.respondWith(fromCache(request, true)); // show the saved photo, update it behind
  }
});
"""


@frappe.whitelist(allow_guest=True, methods=["GET"])
def service_worker():
	response = Response(SERVICE_WORKER, mimetype="application/javascript")
	# Lets a worker served from /api control the /oms page.
	response.headers["Service-Worker-Allowed"] = "/oms"
	response.headers["Cache-Control"] = "no-cache"
	return response
