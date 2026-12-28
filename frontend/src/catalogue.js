import { reactive } from "vue";
import { call } from "./api";
import { syncPrices } from "./prices";
import { syncAdvice } from "./recommend";
import { net } from "./store";

const KEY = "oms-catalogue";
const saved = JSON.parse(localStorage.getItem(KEY) || "null");

export const catalogue = reactive({ items: {}, since: "", stamp: "", interval: 10, ...saved });
export const customers = reactive({ list: JSON.parse(localStorage.getItem("oms-customers") || "[]") });

// Party -> positions in `codes` of the items it buys most, for the order of the tiles.
const USUAL = "oms-usual";
const DAY = 24 * 60 * 60 * 1000;
export const usual = reactive({ codes: [], parties: {}, bought: null, ...JSON.parse(localStorage.getItem(USUAL) || "{}") });
export const usualOf = (customer) =>
  usual.user === window.oms_user ? (usual.parties[customer] || []).map((i) => usual.codes[i]) : [];

// Never invoiced to this party before. Says nothing while the history or the item is not known.
export function isFirst(customer, code) {
  if (!customer || !usual.bought || usual.user !== window.oms_user) return false;
  const at = usual.codes.indexOf(code);
  return at >= 0 && !(usual.bought[customer] || []).includes(at);
}

const keep = () => localStorage.setItem(KEY, JSON.stringify(catalogue));
let busy = false;
let customersAt = 0;
let usualAsked = 0;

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
    syncUsual(); // not awaited: orders must not wait for it
    syncPrices();
    syncAdvice();
    if (Date.now() - customersAt > 10 * 60 * 1000) await syncCustomers();
    await keepPhotos();
  } catch (e) {
    if (e.offline) net.online = false;
    if (e.auth) net.auth = true;
  } finally {
    busy = false;
  }
}

// Once a day, or when the item list or the user changes. Without it the tiles are simply A to Z.
async function syncUsual() {
  const fresh = usual.bought && usual.user === window.oms_user && usual.stamp === catalogue.stamp && Date.now() - usual.at < DAY;
  if (fresh || Date.now() - usualAsked < 10 * 60 * 1000) return;
  usualAsked = Date.now();
  const stamp = catalogue.stamp;
  try {
    const res = await call("sales_oms.api.get_usual_items");
    Object.assign(usual, { ...res, user: window.oms_user, stamp, at: Date.now() });
    localStorage.setItem(USUAL, JSON.stringify(usual));
  } catch {}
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
