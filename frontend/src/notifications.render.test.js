import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const recent = (h) => new Date(Date.now() - h * 3600000).toISOString().replace("Z", "");

function fake(extra = {}) {
  const ws = { id: "w1", name: "Acme", slug: "acme", role: "admin", created_at: "2026-01-01T00:00:00", permissions: ["approval:decide", "agent:run"] };
  const routes = { "GET /auth/me": { id: "u1", email: "a@b.co", full_name: "Ann" }, "GET /workspaces": [ws], "GET /workspaces/w1": ws,
    "GET /workspaces/w1/credentials": [], "GET /workspaces/w1/ai/status": { source: "platform", ready: true }, ...extra };
  global.fetch = jest.fn(async (url, init = {}) => {
    const body = routes[`${init.method || "GET"} ${url}`];
    return { ok: body !== undefined, status: body !== undefined ? 200 : 404, headers: { get: () => null }, json: async () => body ?? { detail: "nope" } };
  });
}
async function mount(path) {
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  await act(async () => { createRoot(el).render(<App />); });
  await flush(); await flush();
  return el;
}
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; });

test("A4: waiting approvals show a badge on Approvals and in the bell; opening one marks it read and goes to the page", async () => {
  fake({ "GET /workspaces/w1/approvals?limit=50": [{ id: "a1", tool_id: "email", status: "PENDING", can_decide: true, requested_by: "u2", created_at: recent(1), risk: "medium" }],
    "GET /workspaces/w1/plans?limit=30": [{ id: "p1", status: "failed", requested_by: "u1", title: "Show qualified leads", finished_at: recent(2), created_at: recent(3) }] });
  saveSession("tok", 3600, false);
  const el = await mount("/");
  expect(el.querySelector('[data-testid="notif-badge"]').textContent).toBe("2");
  expect(el.querySelector('button[aria-current], .nav[title="Approvals waiting for you"]') || el.textContent).toBeTruthy();
  expect(el.querySelector('.badge[title="Approvals waiting for you"]').textContent).toBe("1");
  const bell = el.querySelector('button[aria-controls="notif-panel"]');
  await act(async () => { bell.click(); });
  expect(el.textContent).toContain("1 approval is waiting for your decision.");
  expect(el.textContent).toContain("Show qualified leads");
  const item = Array.from(el.querySelectorAll(".notif-item")).find((b) => b.textContent.includes("failed") === false && b.textContent.includes("waiting"));
  await act(async () => { item.click(); });
  await flush();
  expect(window.location.pathname).toBe("/approvals");
  expect(el.querySelector('[data-testid="notif-badge"]').textContent).toBe("1");
});

test("A4: when the lookups fail the bell stays quiet and the page still works", async () => {
  fake();
  saveSession("tok", 3600, false);
  const el = await mount("/");
  expect(el.querySelector('[data-testid="notif-badge"]')).toBeNull();
  await act(async () => { el.querySelector('button[aria-controls="notif-panel"]').click(); });
  expect(el.textContent).toContain("Nothing new");
  expect(el.querySelector('[role="alert"]')).toBeNull();
});

test("A4: mark all as read clears the badge and survives a reload", async () => {
  fake({ "GET /workspaces/w1/approvals?limit=50": [{ id: "a1", tool_id: "email", status: "PENDING", can_decide: true, requested_by: "u2", created_at: recent(1), risk: "low" }] });
  saveSession("tok", 3600, false);
  let el = await mount("/");
  await act(async () => { el.querySelector('button[aria-controls="notif-panel"]').click(); });
  const all = Array.from(el.querySelectorAll("button")).find((b) => b.textContent === "Mark all as read");
  await act(async () => { all.click(); });
  expect(el.querySelector('[data-testid="notif-badge"]')).toBeNull();
  document.body.innerHTML = "";
  el = await mount("/");
  expect(el.querySelector('[data-testid="notif-badge"]')).toBeNull();
});

test("A4: a role without plan rights never asks for plans", async () => {
  fake({ "GET /workspaces/w1/approvals?limit=50": [] });
  global.fetch.mockClear();
  saveSession("tok", 3600, false);
  const ws = { id: "w1", name: "Acme", slug: "acme", role: "viewer", created_at: "2026-01-01T00:00:00", permissions: [] };
  const base = global.fetch;
  global.fetch = jest.fn(async (url, init) => (url === "/workspaces/w1" || url === "/workspaces" ? { ok: true, status: 200, headers: { get: () => null }, json: async () => (url === "/workspaces" ? [ws] : ws) } : base(url, init)));
  await mount("/");
  const urls = global.fetch.mock.calls.map((c) => c[0]);
  expect(urls).toContain("/workspaces/w1/approvals?limit=50");
  expect(urls.some((u) => /\/plans/.test(u))).toBe(false);
});
