// Orders live on the tablet first. Anything not yet on the server is sent on a timer.
import { reactive } from "vue";
import { call } from "./api";

const KEY = "oms-orders";
export const orders = reactive(JSON.parse(localStorage.getItem(KEY) || "{}"));
export const net = reactive({ online: navigator.onLine, auth: false, sending: "" });

// Another user's orders are taken as last stored: their tab may have changed them since this page was opened.
export const persist = () => {
  const stored = Object.entries(JSON.parse(localStorage.getItem(KEY) || "{}")).filter(([, o]) => o.user !== window.oms_user);
  const own = mine().map((o) => [o.client_uuid, o]);
  localStorage.setItem(KEY, JSON.stringify(Object.fromEntries([...stored, ...own])));
};
export const unsent = (o) => o.rev > o.synced;
// What keeps an order on the tablet, the first thing to do about it: "" when it can be sent.
export const missing = (o) => {
  if (!o.items.length) return "items";
  if (!o.customer) return "party";
  if (!o.items.every((l) => Number(l.qty) > 0)) return "qty";
  return o.delivery_date ? "" : "date";
};
export const complete = (o) => !missing(o);
export const mine = () => Object.values(orders).filter((o) => o.user === window.oms_user);
export const newId = () =>
  crypto.randomUUID ? crypto.randomUUID() : `${Date.now()}-${Math.random().toString(16).slice(2)}`;

const today = () => new Date().toLocaleDateString("en-CA"); // yyyy-mm-dd, local time

export function blankOrder() {
  return {
    client_uuid: newId(), user: window.oms_user, name: "", customer: "", customer_name: "",
    order_date: today(), delivery_date: "", items: [], rev: 0, synced: 0, refused: 0, error: "", updated: 0,
  };
}

export function touch(order) {
  order.rev++;
  order.error = "";
  order.updated = Date.now();
  orders[order.client_uuid] = order;
  persist();
}

export function fromServer(res) {
  const old = orders[res.client_uuid];
  res.items.forEach((r) => Object.assign(r, { rate_uom: r.uom, rate_discount: r.discount }));
  const order = { ...blankOrder(), ...res, updated: old?.updated || Date.now() };
  orders[order.client_uuid] = order;
  persist();
  return orders[order.client_uuid];
}

let queue = Promise.resolve();

// One request at a time, so two saves of one order can never cross.
export function push(order) {
  queue = queue.then(() => send(order));
  return queue;
}

async function send(order) {
  if (!unsent(order)) return true;
  if (!complete(order)) return false;
  const rev = order.rev;
  const asked = order.delivery_date;
  net.sending = order.client_uuid;
  try {
    const sent = [...order.items];
    const res = await call("sales_oms.api.save_order", { order: JSON.stringify(order) });
    if (res.joined) {
      join(order, sent, res, rev);
      Object.assign(net, { online: true, auth: false });
      return true;
    }
    order.name = res.name;
    order.modified = res.modified;
    order.discount_status = res.discount_status;
    // A date picked while this was on the way must not be undone.
    if (order.delivery_date === asked) order.delivery_date = res.delivery_date;
    // Take only the server's row ids, so typing done during the save is not overwritten.
    const used = new Set();
    for (const line of order.items) {
      const row = res.items.find((r) => !used.has(r.row) && r.code === line.code && r.uom === line.uom);
      if (!row) continue;
      used.add((line.row = row.row));
      Object.assign(line, { rate: row.rate, rate_uom: row.uom, rate_discount: row.discount });
    }
    order.synced = rev;
    order.error = "";
    Object.assign(net, { online: true, auth: false });
    return true;
  } catch (e) {
    if (e.offline) net.online = false;
    else if (e.auth) Object.assign(net, { online: true, auth: true });
    else Object.assign(order, { error: e.message, refused: rev });
    return false;
  } finally {
    net.sending = "";
    persist();
  }
}

// The party already had a draft, so the lines went into it: this order becomes that draft.
function join(order, sent, res, rev) {
  res.items.forEach((r) => Object.assign(r, { rate_uom: r.uom, rate_discount: r.discount }));
  sent.forEach((line, i) => {
    const row = res.items.find((r) => r.row === res.joined[i]);
    Object.assign(line, { row: res.joined[i], rate: row?.rate, rate_uom: row?.uom, rate_discount: row?.discount });
  });
  const rest = res.items.filter((r) => !res.joined.includes(r.row));
  const held = orders[res.client_uuid];
  // A copy of that draft with its own unsent changes is kept, and takes these lines too.
  if (held && held !== order && unsent(held)) {
    const has = new Set(held.items.map((l) => l.row));
    held.items.push(...res.items.filter((r) => !has.has(r.row)));
    held.modified = res.modified;
    delete orders[order.client_uuid];
    return;
  }
  delete orders[order.client_uuid];
  order.items.unshift(...rest);
  Object.assign(order, {
    client_uuid: res.client_uuid, name: res.name, modified: res.modified,
    delivery_date: res.delivery_date, order_date: res.transaction_date,
    synced: rev, error: "", discount_status: res.discount_status,
  });
  orders[res.client_uuid] = order;
}

// The open draft of a party, if it has one: an order is added to it, not started beside it.
export async function draftFor(customer, current) {
  const local = () => mine().find((o) => o !== current && o.customer === customer && unsent(o));
  try {
    const res = await call("sales_oms.api.get_draft", { customer });
    if (!res) return local();
    const held = orders[res.client_uuid];
    return held && unsent(held) ? held : fromServer(res);
  } catch (e) {
    if (e.offline) net.online = false;
    // Offline only an order still on the tablet is safe to continue; the server joins the rest.
    return local();
  }
}

// Behind any save already on its way, so that save cannot bring the order back.
export function cancel(order) {
  const done = queue.then(async () => {
    if (order.name) await call("sales_oms.api.cancel_order", { name: order.name, modified: order.modified || "" });
    order.synced = order.rev; // nothing left to send
    delete orders[order.client_uuid];
    persist();
  });
  queue = done.catch(() => {});
  return done;
}

// An order the server refused waits until it is edited, instead of being sent again and again.
export async function syncOrders() {
  for (const order of mine()) {
    if (unsent(order) && complete(order) && !(order.error && order.refused === order.rev)) await push(order);
  }
  const sent = mine().filter((o) => !unsent(o)).sort((a, b) => b.updated - a.updated);
  for (const old of sent.slice(50)) delete orders[old.client_uuid];
  persist();
}
