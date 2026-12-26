import "./setup.js";
import { beforeEach, describe, expect, it, vi } from "vitest";
import { call } from "../src/api";

const json = (status, body) => ({ ok: status < 400, status, json: async () => body });
const page = (token, user) => ({ text: async () => `window.csrf_token = "${token}"; window.oms_user = "${user}";` });

beforeEach(() => {
  window.csrf_token = "old";
  globalThis.fetch = vi.fn();
});

describe("call", () => {
  it("returns the message", async () => {
    fetch.mockResolvedValue(json(200, { message: 5 }));
    expect(await call("x")).toBe(5);
  });

  it("marks network and gateway failures as offline", async () => {
    fetch.mockRejectedValueOnce(new TypeError("Failed to fetch"));
    await expect(call("x")).rejects.toMatchObject({ offline: true });
    fetch.mockResolvedValueOnce(json(503, {}));
    await expect(call("x")).rejects.toMatchObject({ offline: true });
  });

  it("fetches a new token once and retries", async () => {
    fetch
      .mockResolvedValueOnce(json(400, { exc_type: "CSRFTokenError" }))
      .mockResolvedValueOnce(page("new", "rep@example.com"))
      .mockResolvedValueOnce(json(200, { message: "ok" }));
    expect(await call("x")).toBe("ok");
    expect(fetch.mock.calls[2][1].headers["X-Frappe-CSRF-Token"]).toBe("new");
  });

  it("reports an ended session", async () => {
    fetch.mockResolvedValueOnce(json(403, {})).mockResolvedValueOnce(page("", "Guest"));
    await expect(call("x")).rejects.toMatchObject({ auth: true });
  });

  it("shows the server's message without markup", async () => {
    const messages = JSON.stringify([JSON.stringify({ message: "Order <b>SO-1</b> is submitted" })]);
    fetch.mockResolvedValue(json(417, { _server_messages: messages }));
    await expect(call("x")).rejects.toThrow("Order SO-1 is submitted");
  });
});
