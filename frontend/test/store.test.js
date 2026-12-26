import "./setup.js";
import { beforeEach, describe, expect, it, vi } from "vitest";

vi.mock("../src/api", () => ({ call: vi.fn() }));
const { call } = await import("../src/api");
const s = await import("../src/store");

const line = (extra) => ({ code: "A", name: "Item A", qty: 2, uom: "Carton", remarks: "", ...extra });
function order(extra = {}) {
  const o = { ...s.blankOrder(), customer: "C1", items: [line()], ...extra };
  s.touch(o);
  return s.orders[o.client_uuid];
}
const reply = (o) => ({
  name: "SO-1", modified: "m1", delivery_date: "2026-12-30",
  items: o.items.map((l, i) => ({ row: `row${i}`, code: l.code, uom: l.uom })),
});

beforeEach(() => {
  for (const key of Object.keys(s.orders)) delete s.orders[key];
  localStorage.clear();
  call.mockReset();
  Object.assign(s.net, { online: true, auth: false });
});

describe("saving", () => {
  it("keeps the order on the tablet at once", () => {
    const o = order();
    expect(JSON.parse(localStorage.getItem("oms-orders"))[o.client_uuid].customer).toBe("C1");
    expect(s.unsent(o)).toBe(true);
  });

  it("does not send an order without a party, an item or a quantity", async () => {
    for (const bad of [{ customer: "" }, { items: [] }, { items: [line({ qty: 0 })] }, { items: [line({ qty: "" })] }])
      expect(await s.push(order(bad))).toBe(false);
    expect(call).not.toHaveBeenCalled();
  });

  it("takes the server's name, row ids and time", async () => {
    const o = order();
    call.mockResolvedValue(reply(o));
    expect(await s.push(o)).toBe(true);
    expect([o.name, o.items[0].row, o.modified, s.unsent(o)]).toEqual(["SO-1", "row0", "m1", false]);
  });

  it("keeps an edit made while the save was on the way", async () => {
    const o = order();
    call.mockImplementation(async () => {
      o.delivery_date = "2027-01-05";
      o.items[0].qty = 9;
      s.touch(o);
      return reply(o);
    });
    await s.push(o);
    expect([o.delivery_date, o.items[0].qty, s.unsent(o)]).toEqual(["2027-01-05", 9, true]);
  });

  it("sends one request at a time", async () => {
    const o = order();
    let running = 0;
    let most = 0;
    call.mockImplementation(async () => {
      most = Math.max(most, ++running);
      await new Promise((r) => setTimeout(r, 5));
      running--;
      return reply(o);
    });
    const a = s.push(o);
    s.touch(o);
    await Promise.all([a, s.push(o)]);
    expect(most).toBe(1);
  });
});

describe("when it cannot be sent", () => {
  it("waits while offline and sends later", async () => {
    const o = order();
    call.mockRejectedValueOnce(Object.assign(new Error("x"), { offline: true }));
    await s.syncOrders();
    expect([s.net.online, s.unsent(o), o.error]).toEqual([false, true, ""]);
    call.mockResolvedValue(reply(o));
    await s.syncOrders();
    expect([s.net.online, s.unsent(o)]).toEqual([true, false]);
  });

  it("asks for login without losing the order", async () => {
    const o = order();
    call.mockRejectedValue(Object.assign(new Error("x"), { auth: true }));
    await s.syncOrders();
    expect([s.net.auth, s.unsent(o)]).toEqual([true, true]);
  });

  it("does not repeat a refused order until it is edited", async () => {
    const o = order();
    call.mockRejectedValue(new Error("Item is disabled"));
    await s.syncOrders();
    await s.syncOrders();
    expect(call).toHaveBeenCalledTimes(1);
    expect(o.error).toBe("Item is disabled");
    s.touch(o);
    await s.syncOrders();
    expect(call).toHaveBeenCalledTimes(2);
  });

  it("never sends another user's order", async () => {
    order({ user: "other@example.com" });
    await s.syncOrders();
    expect(call).not.toHaveBeenCalled();
  });

  it("keeps only the latest 50 sent orders, and every unsent one", async () => {
    for (let i = 0; i < 60; i++) order({ rev: 0, synced: 1, updated: i });
    for (const o of Object.values(s.orders)) o.synced = o.rev;
    const waiting = order({ customer: "" });
    await s.syncOrders();
    expect(Object.keys(s.orders).length).toBe(51);
    expect(s.orders[waiting.client_uuid]).toBeDefined();
  });
});
