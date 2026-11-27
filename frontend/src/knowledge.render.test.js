import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const ITEM = { id: "m1", kind: "knowledge", title: "Opening hours", content: "We open at 9.", source: { kind: "document", ref: "hours-1", label: "Handbook" }, observed_at: "2026-11-01T00:00:00", expires_at: null, freshness: "stale", stale: true, tags: [], version: 1 };
const MINE = { ...ITEM, id: "m2", kind: "operational", title: "Launch notes", content: "Ship Friday.", source: { kind: "user", ref: "u1", label: null }, freshness: "fresh", stale: false };

function fake(perms, items = [ITEM, MINE]) {
  const ws = { id: "w1", name: "Acme", slug: "acme", role: "admin", created_at: "2026-01-01T00:00:00", permissions: perms };
  const routes = { "GET /auth/me": { id: "u1", email: "a@b.co", full_name: "Ann" }, "GET /workspaces": [ws], "GET /workspaces/w1": ws, "GET /workspaces/w1/approvals?limit=50": [],
    "GET /workspaces/w1/members": [{ user_id: "u1", email: "a@b.co", full_name: "Ann", role: "admin" }],
    "GET /workspaces/w1/memory?limit=200": items, "GET /workspaces/w1/memory/documents": [{ document_id: "hours-1", title: "Handbook", kind: "knowledge", chunks: 3, observed_at: "2026-11-01T00:00:00" }] };
  const sent = [];
  global.fetch = jest.fn(async (url, init = {}) => {
    const m = init.method || "GET";
    if (m !== "GET") { sent.push({ m, url, body: init.body ? JSON.parse(init.body) : null });
      if (url.endsWith("/memory/search")) return { ok: true, status: 200, headers: { get: () => null }, json: async () => ({ hits: [{ ...ITEM, score: 1 }], has_stale: true, considered: 2, truncated: false, budget_truncated: false }) };
      if (m === "DELETE" && !url.includes("/documents/")) return { ok: true, status: 204, headers: { get: () => null }, json: async () => null };
      return { ok: true, status: 200, headers: { get: () => null }, json: async () => ({ document_id: "x", status: "created", chunks: 1, added: 1, replaced: 0, removed: 0, removed_count: 1, ...ITEM }) }; }
    const body = routes[`${m} ${url}`];
    return { ok: body !== undefined, status: body !== undefined ? 200 : 404, headers: { get: () => null }, json: async () => body ?? { detail: "nope" } };
  });
  return sent;
}
async function mount(path) {
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  await act(async () => { createRoot(el).render(<App />); });
  await flush(); await flush();
  return el;
}
const click = (el) => act(async () => { el.click(); });
const btn = (el, t) => Array.from(el.querySelectorAll("button")).find((b) => b.textContent === t);
const type = (el, v) => act(async () => { const set = Object.getOwnPropertyDescriptor(el.tagName === "TEXTAREA" ? HTMLTextAreaElement.prototype : HTMLInputElement.prototype, "value").set; set.call(el, v); el.dispatchEvent(new Event("input", { bubbles: true })); });
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; window.confirm = jest.fn(() => true); });

test("A6: items show their kind, source and freshness; text opens on request", async () => {
  fake(["memory:read", "memory:write", "memory:manage"]);
  saveSession("tok", 3600, false);
  const el = await mount("/knowledge");
  expect(el.textContent).toContain("Opening hours");
  expect(el.textContent).toContain('From the document "Handbook"');
  expect(el.textContent).toContain("May be out of date");
  expect(el.textContent).toContain("Added by you");
  expect(el.textContent).not.toContain("We open at 9.");
  await click(btn(el, "Show text"));
  expect(el.textContent).toContain("We open at 9.");
});

test("A6: an admin adds a note with a forget-after time; the request carries kind, text and seconds", async () => {
  const sent = fake(["memory:read", "memory:write", "memory:manage"]);
  saveSession("tok", 3600, false);
  const el = await mount("/knowledge");
  await type(el.querySelector("#n-title"), "Refund rule");
  await type(el.querySelector("#n-text"), "Refunds within 14 days.");
  await type(el.querySelector("#n-days"), "30");
  await act(async () => { el.querySelector("#n-title").form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
  await flush();
  const post = sent.find((s) => s.m === "POST" && s.url === "/workspaces/w1/memory");
  expect(post.body).toMatchObject({ kind: "knowledge", title: "Refund rule", content: "Refunds within 14 days.", ttl_seconds: 2592000 });
  expect(el.textContent).toContain("Saved.");
});

test("A6: a member cannot add knowledge or documents, and cannot remove company knowledge", async () => {
  fake(["memory:read", "memory:write"]);
  saveSession("tok", 3600, false);
  const el = await mount("/knowledge");
  const opts = Array.from(el.querySelectorAll("#n-kind option")).map((o) => o.value);
  expect(opts).toEqual(["operational", "preference"]);
  expect(el.querySelector("#d-title")).toBeNull();
  const items = el.querySelectorAll('[data-testid="memory-item"]');
  expect(items[0].textContent).not.toContain("Remove");
  expect(items[1].textContent).toContain("Remove");
});

test("A6: a viewer can read and search but has no forms or remove buttons", async () => {
  const sent = fake(["memory:read"]);
  saveSession("tok", 3600, false);
  const el = await mount("/knowledge");
  expect(el.querySelector("#n-title")).toBeNull();
  expect(el.textContent).not.toContain("Remove");
  await type(el.querySelector("#k-q"), "hours");
  await act(async () => { el.querySelector("#k-q").form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
  await flush();
  expect(sent.find((s) => s.url.endsWith("/memory/search")).body).toMatchObject({ query: "hours" });
  expect(el.textContent).toContain("Some of these may be out of date.");
});

test("A6: removing an item asks first and cancelling sends nothing", async () => {
  const sent = fake(["memory:read", "memory:write", "memory:manage"]);
  saveSession("tok", 3600, false);
  const el = await mount("/knowledge");
  window.confirm = jest.fn(() => false);
  await click(el.querySelectorAll('[data-testid="memory-item"]')[1].querySelector(".danger"));
  expect(sent.filter((s) => s.m === "DELETE")).toHaveLength(0);
  window.confirm = jest.fn(() => true);
  await click(el.querySelectorAll('[data-testid="memory-item"]')[1].querySelector(".danger"));
  await flush();
  expect(sent.find((s) => s.m === "DELETE").url).toBe("/workspaces/w1/memory/m2");
});

test("A6: an admin adds a document with a valid generated id, and can remove it", async () => {
  const sent = fake(["memory:read", "memory:write", "memory:manage"]);
  saveSession("tok", 3600, false);
  const el = await mount("/knowledge");
  await type(el.querySelector("#d-title"), "Price list 2026");
  await type(el.querySelector("#d-text"), "Basic plan costs 10.");
  await act(async () => { el.querySelector("#d-title").form.dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
  await flush();
  const put = sent.find((s) => s.m === "PUT");
  expect(put.url).toMatch(/^\/workspaces\/w1\/memory\/documents\/price-list-2026-[a-z0-9]{4}$/);
  expect(put.body).toMatchObject({ title: "Price list 2026", kind: "knowledge" });
  await click(el.querySelector('[data-testid="document"] .danger'));
  await flush();
  expect(sent.find((s) => s.m === "DELETE" && s.url.includes("/documents/hours-1"))).toBeTruthy();
});

test("A6: without memory rights there is no menu entry", async () => {
  fake([]);
  saveSession("tok", 3600, false);
  const el = await mount("/");
  expect(Array.from(el.querySelectorAll("nav button")).some((b) => b.textContent.startsWith("Knowledge"))).toBe(false);
});

test("A6: opening the page directly without memory rights explains and makes no memory call", async () => {
  fake([]);
  saveSession("tok", 3600, false);
  const el = await mount("/knowledge");
  expect(el.textContent).toContain("Your role cannot see the knowledge");
  expect(global.fetch.mock.calls.some((c) => /\/memory/.test(c[0]))).toBe(false);
});
