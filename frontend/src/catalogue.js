import { reactive } from "vue";
import { call } from "./api";
import { net } from "./store";

const KEY = "oms-catalogue";
const saved = JSON.parse(localStorage.getItem(KEY) || "null");

export const catalogue = reactive({ items: {}, since: "", stamp: "", interval: 10, ...saved });
export const customers = reactive({ list: JSON.parse(localStorage.getItem("oms-customers") || "[]") });

const keep = () => localStorage.setItem(KEY, JSON.stringify(catalogue));
let busy = false;
let customersAt = 0;

// First run fetches everything; later runs fetch only items changed since the last one.
export async function syncItems() {
  if (busy) return;
  busy = true;
  try {
    const res = await call("sales_oms.api.get_items", { since: catalogue.since, settings_stamp: catalogue.stamp });
    const next = res.full ? {} : { ...catalogue.items };
    for (const item of res.items) next[item.code] = item;
    const allowed = new Set(res.codes);
    for (const code of Object.keys(next)) if (!allowed.has(code)) delete next[code];
    Object.assign(catalogue, { items: next, since: res.server_time, stamp: res.settings_stamp, interval: res.sync_seconds });
    keep();
    Object.assign(net, { online: true, auth: false });
    await keepPhotos();
    if (Date.now() - customersAt > 10 * 60 * 1000) await syncCustomers();
  } catch (e) {
    if (e.offline) net.online = false;
    if (e.auth) net.auth = true;
  } finally {
    busy = false;
  }
}

async function syncCustomers() {
  customers.list = await call("sales_oms.api.get_customers");
  localStorage.setItem("oms-customers", JSON.stringify(customers.list));
  customersAt = Date.now();
}

// Fetch every photo once, so it is there without a connection (the service worker stores it).
const asked = new Set();
async function keepPhotos() {
  if (!navigator.serviceWorker?.controller) return;
  for (const { image } of Object.values(catalogue.items)) {
    if (!image?.startsWith("/files/") || asked.has(image)) continue;
    asked.add(image);
    await fetch(image).catch(() => asked.delete(image));
  }
}
