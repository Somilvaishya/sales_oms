// "2026-12-29" as people say it.
export function day(text) {
  if (!text) return "";
  const date = new Date(`${text}T00:00`);
  const today = new Date();
  const ago = Math.round((new Date(today.getFullYear(), today.getMonth(), today.getDate()) - date) / 86400000);
  if (ago === 0) return "Today";
  if (ago === 1) return "Yesterday";
  const year = date.getFullYear() === today.getFullYear() ? {} : { year: "numeric" };
  return date.toLocaleDateString("en-IN", { day: "numeric", month: "short", ...year });
}

// Delivery dates: "Wed 30 Dec". `days` from today, as yyyy-mm-dd in local time.
export const when = (text) =>
  text ? new Date(`${text}T00:00`).toLocaleDateString("en-GB", { weekday: "short", day: "numeric", month: "short" }).replace(",", "") : "";
export function inDays(days) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return date.toLocaleDateString("en-CA");
}
// Tomorrow, the days of OMS Settings, and a week.
export function dateChoices() {
  const own = Number(window.oms_features?.delivery_days) || 3;
  const label = (days) => (days === 1 ? "Tomorrow" : days === 7 ? "1 week" : `${days} days`);
  return [...new Set([1, own, 7])].sort((a, b) => a - b).map((days) => ({ label: label(days), date: inDays(days) }));
}

// A discount as it may be given: 0 to 99 percent.
export const percent = (value) => Math.min(99, Math.max(0, Number(value) || 0));

// Quantities are added per unit: boxes and pieces must not become one number.
export function perUnit(lines) {
  const sum = {};
  for (const l of lines) sum[l.uom] = Math.round(((sum[l.uom] || 0) + (Number(l.qty) || 0)) * 1000) / 1000;
  return Object.entries(sum).map(([uom, qty]) => `${qty} ${uom}`).join(", ");
}

export const initials = (name) => (name || "?").split(/\s+/).slice(0, 2).map((w) => w[0]).join("").toUpperCase();
