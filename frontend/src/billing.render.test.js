import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";
import { navigate } from "./billing";

jest.mock("./billing", () => ({ ...jest.requireActual("./billing"), navigate: jest.fn() }));
global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const FREE = { enabled: true, plan: "free", status: null, current_period_end: null, cancel_at_period_end: false, payment_problem: false, monthly_ai_cap_units: 100000 };
const PAID = { ...FREE, plan: "paid", status: "active", current_period_end: "2026-12-19T10:00:00Z", monthly_ai_cap_units: null };

function fake(perms, view, replies = {}) {
  const ws = { id: "w1", name: "Acme", slug: "acme", role: "owner", created_at: "2026-01-01T00:00:00", permissions: perms };
  const routes = { "GET /auth/me": { id: "u1", email: "a@b.co", full_name: "Ann" }, "GET /workspaces": [ws], "GET /workspaces/w1": ws, "GET /workspaces/w1/approvals?limit=50": [], "GET /workspaces/w1/plans?limit=30": [], "GET /workspaces/w1/billing": view, ...replies };
  const posts = [], gets = [];
  global.fetch = jest.fn(async (url, init = {}) => {
    const m = init.method || "GET"; if (m === "GET") gets.push(url); else posts.push(`${m} ${url}`);
    const body = routes[`${m} ${url}`];
    return { ok: body !== undefined && !(body && body.__status), status: body && body.__status ? body.__status : body !== undefined ? 200 : 404, headers: { get: () => null }, json: async () => (body && body.__body) || body || { detail: "nope" } };
  });
  return { posts, gets };
}
async function mount(path) {
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  await act(async () => { createRoot(el).render(<App />); });
  await flush(); await flush();
  return el;
}
const click = (el, text) => act(async () => { Array.from(el.querySelectorAll("button")).find((b) => b.textContent === text).click(); });
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; navigate.mockClear(); });

test("B4: an owner on the free plan sees the allowance and can upgrade; the browser goes to Polar's link", async () => {
  const { posts } = fake(["*", "workspace:update", "billing:manage"], FREE, { "POST /workspaces/w1/billing/checkout": { url: "https://polar.sh/checkout/abc" } });
  saveSession("tok", 3600, false);
  const el = await mount("/billing");
  expect(el.querySelector("[data-testid=plan-status]").textContent).toMatch(/Free plan/);
  expect(el.querySelector("[data-testid=ai-allowance]").textContent).toContain("100K");
  expect(Array.from(el.querySelectorAll("button")).some((b) => b.textContent === "Manage billing")).toBe(false);
  await click(el, "Upgrade");
  expect(posts).toEqual(["POST /workspaces/w1/billing/checkout"]);
  expect(navigate).toHaveBeenCalledWith("https://polar.sh/checkout/abc");
});

test("B4: an odd link from the server is never followed", async () => {
  fake(["*", "workspace:update", "billing:manage"], FREE, { "POST /workspaces/w1/billing/checkout": { url: "https://evil.example/pay" } });
  saveSession("tok", 3600, false);
  const el = await mount("/billing");
  await click(el, "Upgrade");
  expect(navigate).not.toHaveBeenCalled();
  expect(el.querySelector("[role=alert]").textContent).toMatch(/unexpected answer/);
});

test("B4: a paid owner can open the portal and cannot upgrade again", async () => {
  const { posts } = fake(["*", "workspace:update", "billing:manage"], PAID, { "POST /workspaces/w1/billing/portal": { url: "https://polar.sh/portal/xyz" } });
  saveSession("tok", 3600, false);
  const el = await mount("/billing");
  expect(el.querySelector("[data-testid=plan-status]").textContent).toMatch(/Paid plan.*Renews on December 19, 2026/);
  expect(el.querySelector("[data-testid=ai-allowance]").textContent).toContain("no cap");
  expect(Array.from(el.querySelectorAll("button")).some((b) => b.textContent === "Upgrade")).toBe(false);
  await click(el, "Manage billing");
  expect(posts).toEqual(["POST /workspaces/w1/billing/portal"]);
  expect(navigate).toHaveBeenCalledWith("https://polar.sh/portal/xyz");
});

test("B4: an admin sees the plan but no buttons, and a provider error shows plain words", async () => {
  fake(["workspace:update"], FREE);
  saveSession("tok", 3600, false);
  const el = await mount("/billing");
  expect(el.textContent).toMatch(/Only the workspace owner can change the plan/);
  expect(el.querySelectorAll("button.btn").length).toBe(0);
  document.body.innerHTML = "";
  fake(["*", "workspace:update", "billing:manage"], FREE, { "POST /workspaces/w1/billing/checkout": { __status: 502, __body: { detail: { code: "billing_provider_error", message: "x" } } } });
  const el2 = await mount("/billing");
  await click(el2, "Upgrade");
  expect(el2.querySelector("[role=alert]").textContent).toMatch(/payment provider could not complete/);
  expect(navigate).not.toHaveBeenCalled();
});

test("B4: when billing is off the page says so and offers nothing to buy", async () => {
  fake(["*", "workspace:update", "billing:manage"], { ...FREE, enabled: false });
  saveSession("tok", 3600, false);
  const el = await mount("/billing");
  expect(el.textContent).toMatch(/Billing is off/);
  expect(el.querySelectorAll("button.btn").length).toBe(0);
});

test("B4: members have no Billing menu item and no billing call is made", async () => {
  const { gets } = fake(["ai:use"], FREE);
  saveSession("tok", 3600, false);
  const el = await mount("/billing");
  expect(el.textContent).toMatch(/available to workspace admins and owners/);
  expect(Array.from(el.querySelectorAll("nav button")).some((b) => b.textContent === "Billing")).toBe(false);
  expect(gets.some((u) => u.includes("/billing"))).toBe(false);
});

test("B4: coming back from checkout says the plan updates when payment is confirmed, and does not claim it is paid", async () => {
  fake(["*", "workspace:update", "billing:manage"], FREE);
  saveSession("tok", 3600, false);
  const el = await mount("/billing?checkout=done");
  expect(el.querySelector("[role=status]").textContent).toMatch(/updates as soon as the payment is confirmed/);
  expect(el.querySelector("[data-testid=plan-status]").textContent).toMatch(/Free plan/);
});
