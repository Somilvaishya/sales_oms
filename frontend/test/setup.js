// The little of the browser that store.js and api.js touch.
const data = new Map();
globalThis.localStorage = {
  getItem: (k) => data.get(k) ?? null,
  setItem: (k, v) => data.set(k, String(v)),
  removeItem: (k) => data.delete(k),
  clear: () => data.clear(),
};
globalThis.window = { csrf_token: "old", oms_user: "rep@example.com" };
Object.defineProperty(globalThis, "navigator", { value: { onLine: true }, configurable: true });
