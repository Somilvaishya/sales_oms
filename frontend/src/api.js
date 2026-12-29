// Errors carry `offline` (server not reached) or `auth` (session over), so callers can
// keep the order on the tablet and try again later.
function fail(message, extra) {
  return Object.assign(new Error(message), extra);
}

async function freshPage() {
  const html = await (await fetch("/oms", { cache: "no-store" })).text();
  return {
    token: html.match(/csrf_token = "([^"]*)"/)?.[1],
    user: JSON.parse(html.match(/oms_user = ("(?:[^"\\]|\\.)*")/)?.[1] || '""'),
  };
}

// Whoever is logged in now, maybe from another tab, is logged out, so that the next one can log in.
export async function endLogin() {
  const page = await freshPage().catch(() => null);
  if (!page?.user || page.user === "Guest") return;
  window.csrf_token = page.token; // only this session's own token can end it
  await call("logout").catch(() => {});
}

export async function call(method, args = {}, retried = false) {
  let res;
  try {
    res = await fetch(`/api/method/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": window.csrf_token, "X-OMS-User": encodeURIComponent(window.oms_user || "") },
      body: JSON.stringify(args),
      signal: AbortSignal.timeout(30000),
    });
  } catch {
    throw fail("No connection to the server", { offline: true });
  }
  const body = await res.json().catch(() => ({}));
  if (res.ok) return body.message;
  if ([502, 503, 504].includes(res.status)) throw fail("Server is not reachable", { offline: true });

  if (res.status === 401 && method !== "login") throw fail("Login again to send your orders", { auth: true });

  // A page opened from the cache can hold an old CSRF token.
  if (!retried && method !== "login" && [400, 403].includes(res.status)) {
    const page = await freshPage().catch(() => null);
    // Someone else logged in since, maybe in another tab: never send this user's orders as them.
    if (page?.user && page.user !== window.oms_user) throw fail("Login again to send your orders", { auth: true });
    if (page?.token && page.token !== window.csrf_token) {
      window.csrf_token = page.token;
      return call(method, args, true);
    }
  }
  throw fail(told(body));
}
function told(body) {
  try {
    return JSON.parse(JSON.parse(body._server_messages)[0]).message.replace(/<[^>]+>/g, "");
  } catch {
    return body.exc_type || "The server refused the request";
  }
}

// A PDF. A long pending sheet takes the server its time.
export async function getFile(url, signal) {
  const late = new AbortController();
  const timer = setTimeout(() => late.abort(), 180000);
  signal?.addEventListener("abort", () => late.abort());
  try {
    let res, file;
    try {
      res = await fetch(url, { headers: { Accept: "application/pdf, application/json", "X-OMS-User": encodeURIComponent(window.oms_user || "") }, cache: "no-store", signal: late.signal });
      if (res.ok) file = await res.blob();
    } catch {
      throw fail("No connection to the server. Try again.", { offline: true });
    }
    if (file?.type.includes("pdf")) return file;
    if ([502, 503, 504].includes(res.status)) throw fail("The server took too long. Try again.", { offline: true });
    if (res.status === 401) throw fail("Your login has ended. Go back and log in again.", { auth: true });
    throw fail(told(await res.json().catch(() => ({}))), { told: true });
  } finally {
    clearTimeout(timer);
  }
}
