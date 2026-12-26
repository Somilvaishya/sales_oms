// Orders live on the tablet first. Anything not yet on the server is sent on a timer.
import { reactive } from "vue";
import { call } from "./api";

const KEY = "oms-orders";
export const orders = reactive(JSON.parse(localStorage.getItem(KEY) || "{}"));
export const net = reactive({ online: navigator.onLine, auth: false, sending: "" });

export const persist = () => localStorage.setItem(KEY, JSON.stringify(orders));
export const unsent = (o) => o.rev > o.synced;
export const complete = (o) => Boolean(o.customer && o.items.length && o.items.every((l) => Number(l.qty) > 0));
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
    const res = await call("sales_oms.api.save_order", { order: JSON.stringify(order) });
    order.name = res.name;
    order.modified = res.modified;
    // A date picked while this was on the way must not be undone.
    if (order.delivery_date === asked) order.delivery_date = res.delivery_date;
    // Take only the server's row ids, so typing done during the save is not overwritten.
    const used = new Set();
    for (const line of order.items) {
      const row = res.items.find((r) => !used.has(r.row) && r.code === line.code && r.uom === line.uom);
      if (row) used.add((line.row = row.row));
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

// An order the server refused waits until it is edited, instead of being sent again and again.
export async function syncOrders() {
  for (const order of mine()) {
    if (unsent(order) && complete(order) && !(order.error && order.refused === order.rev)) await push(order);
  }
  const sent = mine().filter((o) => !unsent(o)).sort((a, b) => b.updated - a.updated);
  for (const old of sent.slice(50)) delete orders[old.client_uuid];
  persist();
}
