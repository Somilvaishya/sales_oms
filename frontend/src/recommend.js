// Which items to offer a party first, and why. Server side: sales_oms/recommend.py, which keeps the stock to itself.
import { reactive } from "vue";
import { call } from "./api";
import { catalogue } from "./catalogue";

const KEY = "oms-recommend";
const EVERY = 60 * 60 * 1000;
const MOST = 12;
const FAR_LESS = 0.7; // billed lately, but under 30% of its earlier pace
const LARGEST = 1500000; // characters; the orders share this storage
export const advice = reactive({ on: 0, ...JSON.parse(localStorage.getItem(KEY) || "{}") });
let asked = 0;

export async function syncAdvice() {
  const fresh = advice.user === window.oms_user && advice.stamp === catalogue.stamp && Date.now() - advice.at < EVERY;
  if (fresh || Date.now() - asked < 60000) return;
  asked = Date.now();
  const stamp = catalogue.stamp;
  try {
    Object.assign(advice, await call("sales_oms.recommend.get_recommendations"), { user: window.oms_user, stamp, at: Date.now() });
    const text = JSON.stringify(advice);
    if (text.length < LARGEST) localStorage.setItem(KEY, text);
    else localStorage.removeItem(KEY);
  } catch {}
}

const MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split(" ");
const month = (text) => `${MONTHS[Number(text.slice(5, 7)) - 1]} ${text.slice(0, 4)}`;
// Kept in the stock unit, said in the unit it is ordered in: 480 Nos are 20 Box.
function say(item, qty) {
  const factor = item.uoms[item.default_uom] || 1;
  return qty >= factor ? `${Math.round((qty / factor) * 10) / 10} ${item.default_uom}` : `${qty} ${item.stock_uom}`;
}

// { rank: Map of recommended items, tags: {item: { text, kind }}, lately: Set } for a party.
export function adviceFor(customer) {
  const none = { rank: new Map(), tags: {}, lately: new Set() };
  if (!customer || !advice.on || advice.user !== window.oms_user) return none;
  const bought = new Map((advice.parties[customer] || []).map(([at, old, last, recent]) => [at, { old, last, recent }]));
  const most = Math.max(1, ...[...bought.values()].map((b) => b.old));
  const best = new Set(advice.best);
  const tags = {};
  const lately = new Set(); // has it already: not recommended, and after the other usual items
  const scored = [];
  advice.codes.forEach((code, at) => {
    const item = catalogue.items[code];
    if (!item) return;
    const { old = 0, last = "", recent = 0 } = bought.get(at) || {};
    // By the month, as the time before is longer. 0: as much as ever, 1: bought before and not at all now.
    const less = old ? Math.max(0, 1 - recent / advice.months / (old / advice.months_before)) : 0;
    const dropped = less >= FAR_LESS;
    if (recent) {
      const now = `${say(item, recent)} in last ${advice.months} months`;
      tags[code] = dropped ? { kind: "before", text: `${now}, before ${say(item, old)}` } : { kind: "recent", text: now };
      if (!dropped) lately.add(code);
    }
    else if (old) tags[code] = { kind: "before", text: `Bought ${say(item, old)}, ${month(last)}` };
    else if (best.has(at)) tags[code] = { kind: "best", text: "Best seller" };
    if (advice.base[at] === null || lately.has(code)) return;
    const score = advice.base[at] + advice.weigh_party * less * (Math.log1p(old) / Math.log1p(most));
    if (score > 0) scored.push({ code, score });
  });
  scored.sort((a, b) => b.score - a.score);
  const top = scored.slice(0, Math.min(MOST, Math.ceil(advice.codes.length / 3)));
  for (const { code } of top) tags[code] ||= { kind: "best", text: "Recommended" };
  return { rank: new Map(top.map(({ code }, i) => [code, i])), tags, lately };
}

export const switchesFor = (order) =>
  call("sales_oms.recommend.get_switches", { lines: JSON.stringify(order.items.map(({ code, qty, uom }) => ({ code, qty, uom }))) });
