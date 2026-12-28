// The season's prices on the tablet. A price for the unit itself comes before one worked out from the stock unit, as
// in ERPNext. Server side: sales_oms/prices.py.
import { reactive } from "vue";
import { call } from "./api";
import { catalogue } from "./catalogue";

const KEY = "oms-prices";
const EVERY = 10 * 60 * 1000;
export const prices = reactive({ list: "", currency: "INR", flat: 0, prices: {}, abroad: [], ...JSON.parse(localStorage.getItem(KEY) || "{}") });
let at = 0;
let stamp = "";

export async function syncPrices() {
  if (Date.now() - at < EVERY && stamp === catalogue.stamp) return;
  [at, stamp] = [Date.now(), catalogue.stamp];
  try {
    Object.assign(prices, await call("sales_oms.prices.get_prices"), { user: window.oms_user });
    localStorage.setItem(KEY, JSON.stringify(prices));
  } catch {
    at = Date.now() - EVERY + 60000; // again in a minute; the last prices stay
  }
}

export const showsPrices = (customer) => Boolean(prices.list && prices.user === window.oms_user && !prices.abroad.includes(customer));

// 0 when there is no price.
export function priceOf(customer, code, uom) {
  const item = catalogue.items[code];
  const rates = prices.prices[code];
  if (!item || !rates || !showsPrices(customer)) return 0;
  return rates[uom] ?? (rates[item.stock_uom] || 0) * (prices.flat ? 1 : item.uoms[uom] || 1);
}
// A saved line has the rate it was booked at, which the office may have changed.
export const rateOf = (customer, line) =>
  line.rate && line.rate_uom === line.uom && (line.rate_discount || 0) === (Number(line.discount) || 0)
    ? line.rate
    : priceOf(customer, line.code, line.uom) * (1 - (Number(line.discount) || 0) / 100);

const formats = {};
export function money(amount) {
  const { currency } = prices;
  formats[currency] ||= new Intl.NumberFormat("en-IN", { style: "currency", currency, minimumFractionDigits: 0, maximumFractionDigits: 2 });
  return formats[currency].format(amount);
}
