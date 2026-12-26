// Errors carry `offline` (server not reached) or `auth` (session over), so callers can
// keep the order on the tablet and try again later.
function fail(message, extra) {
  return Object.assign(new Error(message), extra);
}

async function freshPage() {
  const html = await (await fetch("/oms", { cache: "no-store" })).text();
  return {
    token: html.match(/csrf_token = "([^"]*)"/)?.[1],
    guest: /oms_user = "Guest"/.test(html),
  };
}

export async function call(method, args = {}, retried = false) {
  let res;
  try {
    res = await fetch(`/api/method/${method}`, {
      method: "POST",
      headers: { "Content-Type": "application/json", "X-Frappe-CSRF-Token": window.csrf_token },
      body: JSON.stringify(args),
      signal: AbortSignal.timeout(30000),
    });
  } catch {
    throw fail("No connection to the server", { offline: true });
  }
  const body = await res.json().catch(() => ({}));
  if (res.ok) return body.message;
  if ([502, 503, 504].includes(res.status)) throw fail("Server is not reachable", { offline: true });

  // A page opened from the cache can hold an old CSRF token.
  if (!retried && method !== "login" && [400, 403].includes(res.status)) {
    const page = await freshPage().catch(() => null);
    if (page?.guest) throw fail("Login again to send your orders", { auth: true });
    if (page?.token && page.token !== window.csrf_token) {
      window.csrf_token = page.token;
      return call(method, args, true);
    }
  }
  let message = body.exc_type || "The server refused the request";
  try {
    message = JSON.parse(JSON.parse(body._server_messages)[0]).message.replace(/<[^>]+>/g, "");
  } catch {}
  throw fail(message);
}
