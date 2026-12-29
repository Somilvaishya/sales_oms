// Who is using this tablet: the names with a PIN, the lock, and switching. Server side: sales_oms/quick.py.
import { reactive, ref } from "vue";
import { ask } from "./ask";
import { call } from "./api";
import { complete, mine, missing, net, orders, syncOrders, unsent } from "./store";

export const quick = reactive({ people: [], name: "", allowed: false, mine: false, can_set: false, idle_minutes: 0, ...window.oms_quick });
// What a PIN needs once: the password, or on an ERP without passwords the name of its login (sales_oms/login.py).
const ways = window.oms_login || {};
const other = ways.password === false && (ways.providers?.find((p) => p.asks) || ways.providers?.[0]);
export const fullLogin = other ? other.label : "password";
export const withLogin = other ? `with ${other.label}` : "with your password";
export const loggedIn = Boolean(window.oms_user && window.oms_user !== "Guest");
export const locked = ref(!loggedIn);
export const locking = ref(false);

// ---- idle: the time of the last touch is kept, so a tablet opened again after a break is locked too
const SEEN = "oms-seen";
let seen = quick.can_set ? Date.now() : Number(localStorage.getItem(SEEN)) || Date.now();
let written = 0;
export function active() {
  seen = Date.now();
  if (seen - written > 5000) localStorage.setItem(SEEN, (written = seen));
}
const idle = () => loggedIn && quick.mine && quick.idle_minutes > 0 && Date.now() - seen > quick.idle_minutes * 60000;
let retry = 0;
export function watchIdle() {
  for (const event of ["pointerdown", "keydown"]) window.addEventListener(event, () => !locked.value && !locking.value && active(), true);
  const check = () => idle() && !locked.value && Date.now() > retry && ((retry = Date.now() + 20000), leave({ auto: true }));
  check();
  setInterval(check, 5000);
  document.addEventListener("visibilitychange", () => !document.hidden && check());
}

// ---- the order on screen, to come back to it after the lock
const OPEN = "oms-open";
export const keepOpen = (order) => {
  if (order) sessionStorage.setItem(OPEN, JSON.stringify({ user: window.oms_user, uuid: order.client_uuid, name: order.name }));
  else sessionStorage.removeItem(OPEN);
};
export function reopen() {
  const kept = JSON.parse(sessionStorage.getItem(OPEN) || "null");
  if (kept?.user !== window.oms_user) return null;
  return orders[kept.uuid] ? { uuid: kept.uuid, name: kept.name } : null;
}

// ---- leaving: send what is waiting, end the ERP session, show the names
export async function leave({ auto = false } = {}) {
  if (locking.value) return false;
  locking.value = true;
  try {
    await Promise.race([syncOrders(), new Promise((done) => setTimeout(done, 10000))]);
    const stuck = mine().filter((o) => unsent(o) && complete(o));
    const refused = stuck.filter((o) => o.error);
    // Without a connection nobody else could log in: the user goes on working. When the login itself
    // has ended, the orders wait on the tablet for this user's next one.
    if (!net.auth && stuck.length > refused.length) return refuse(auto);
    // A lock by itself does not ask: these orders wait here, and the open one comes back after the PIN.
    if (!auto && !(await leaveUnsent([...refused, ...mine().filter((o) => unsent(o) && o.items.length && !complete(o))]))) return false;
    try {
      await call("logout");
    } catch (e) {
      if (e.offline) net.online = false;
      if (!e.auth) return refuse(auto);
    }
    for (const key of ["oms-list", "oms-customers", "oms-usual", "oms-prices", "oms-recommend"]) localStorage.removeItem(key);
    await forgetPage();
    locked.value = true;
    return true;
  } finally {
    locking.value = false;
  }
}
const LACKS = { party: "no party", qty: "a quantity is missing", date: "no delivery date" };
async function leaveUnsent(held) {
  if (!held.length) return true;
  const list = held.map((o) => `${o.customer_name || "Order without party"}: ${o.error ? "refused by ERPNext" : LACKS[missing(o)]}`);
  return ask({
    title: held.length === 1 ? "1 order is not sent" : `${held.length} orders are not sent`,
    text: `${list.join("\n")}\n\nNothing is lost: they stay on this tablet until you log in here again.`,
    buttons: [{ label: "Go back to my orders", value: false, kind: "primary" }, { label: "Switch user, send later", value: true }],
  });
}
function refuse(auto) {
  if (!auto) ask({ title: "No internet", text: "Changing the user needs internet, so that your orders are sent first. You can go on working." });
  return false;
}
// The names as they are now: a PIN may have been set since this page was opened.
export async function readPeople() {
  const page = await fetch("/oms", { cache: "no-store" }).catch(() => null);
  if (page?.ok) {
    const now = (await page.clone().text()).match(/oms_quick = (\{.*\});/)?.[1];
    if (now) quick.people = JSON.parse(now).people;
  }
  return page;
}
// The page as anyone sees it now: it has the names, and takes the place of this user's page saved for offline use.
async function forgetPage() {
  const page = await readPeople();
  if (!window.caches) return;
  for (const key of await caches.keys()) {
    if (!key.startsWith("oms-")) continue;
    const cache = await caches.open(key);
    await cache.delete("/oms");
    if (page?.ok) await cache.put("/oms", page.clone());
  }
}

export function enter() {
  active();
  localStorage.setItem(SEEN, Date.now());
  location.reload(); // brings the new user's page and CSRF token
}
