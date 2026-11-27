import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const VIEW = { month: "2026-11", resets_on: "2026-12-01", source: "platform", platform_units: 8500, own_key_units: 0, total_units: 8500, calls: 12, failed_calls: 1,
  platform_cap_units: 10000, workspace_cap_units: null, status: "warning", blocked_by: null, percent: 85,
  days: [{ day: "2026-11-17", units: 6000, calls: 8 }, { day: "2026-11-18", units: 2500, calls: 4 }], last_month_units: 4200 };

function fake(perms, view = VIEW) {
  const ws = { id: "w1", name: "Acme", slug: "acme", role: "admin", created_at: "2026-01-01T00:00:00", permissions: perms };
  const routes = { "GET /auth/me": { id: "u1", email: "a@b.co", full_name: "Ann" }, "GET /workspaces": [ws], "GET /workspaces/w1": ws, "GET /workspaces/w1/approvals?limit=50": [], "GET /workspaces/w1/plans?limit=30": [], "GET /workspaces/w1/ai-usage": view };
  const sent = [], gets = [];
  global.fetch = jest.fn(async (url, init = {}) => {
    const m = init.method || "GET";
    if (m === "PUT") { sent.push({ url, body: JSON.parse(init.body) }); const v = { ...view, workspace_cap_units: JSON.parse(init.body).monthly_cap_units };
      return { ok: true, status: 200, headers: { get: () => null }, json: async () => v }; }
    gets.push(url);
    const body = routes[`${m} ${url}`];
    return { ok: body !== undefined, status: body !== undefined ? 200 : 404, headers: { get: () => null }, json: async () => body ?? { detail: "nope" } };
  });
  return { sent, gets };
}
async function mount(path) {
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  await act(async () => { createRoot(el).render(<App />); });
  await flush(); await flush();
  return el;
}
const type = (input, value) => act(async () => { const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set; set.call(input, value); input.dispatchEvent(new Event("input", { bubbles: true })); });
const submit = (el) => act(async () => { el.querySelector("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; });

test("B3: an admin sees the status, the month's numbers, the plan allowance and the day-by-day list", async () => {
  fake(["audit:read", "policy:update"]);
  saveSession("tok", 3600, false);
  const el = await mount("/usage");
  expect(el.textContent).toContain("November 2026");
  expect(el.querySelector("[data-testid=usage-status]").textContent).toMatch(/Close to the limit.*85%/);
  expect(el.querySelector("[data-testid='tile-Used']").textContent).toBe("8,500");
  expect(el.querySelector("[data-testid='tile-Requests']").textContent).toBe("12");
  expect(el.querySelector("[data-testid=plan-cap]").textContent).toContain("10K");
  expect(el.querySelectorAll("[data-testid=usage-day]").length).toBe(2);
  expect(el.querySelector("[role=progressbar]").getAttribute("aria-valuenow")).toBe("85");
  expect(el.textContent).toMatch(/not in money/);
});

test("B3: saving a limit sends the number, and a bad entry sends nothing", async () => {
  const { sent } = fake(["audit:read", "policy:update"]);
  saveSession("tok", 3600, false);
  const el = await mount("/usage");
  const input = el.querySelector("#u-cap");
  await type(input, "abc"); await submit(el);
  expect(sent.length).toBe(0);
  expect(el.querySelector("[role=alert]").textContent).toMatch(/Type a number/);
  await type(input, "50k"); await submit(el);
  expect(sent).toEqual([{ url: "/workspaces/w1/ai-usage/limit", body: { monthly_cap_units: 50000 } }]);
  expect(el.querySelector("[role=status]").textContent).toBe("Limit saved.");
  const remove = Array.from(el.querySelectorAll("button")).find((b) => b.textContent === "Remove limit");
  await act(async () => { remove.click(); });
  expect(sent[1].body).toEqual({ monthly_cap_units: null });
});

test("B3: a blocked workspace says the AI is paused and why", async () => {
  fake(["audit:read", "policy:update"], { ...VIEW, status: "blocked", blocked_by: "workspace", percent: 100, workspace_cap_units: 8000 });
  saveSession("tok", 3600, false);
  const el = await mount("/usage");
  expect(el.querySelector("[data-testid=usage-status]").textContent).toMatch(/Limit reached.*paused.*your admins set.*Dec 1/);
});

test("B3: an admin without the right to change limits sees them read-only", async () => {
  fake(["audit:read"], { ...VIEW, workspace_cap_units: 20000 });
  saveSession("tok", 3600, false);
  const el = await mount("/usage");
  expect(el.querySelector("#u-cap")).toBeNull();
  expect(el.querySelector("[data-testid=own-cap]").textContent).toContain("20K");
});

test("B3: a workspace on its own AI key is told the plan allowance does not apply", async () => {
  fake(["audit:read", "policy:update"], { ...VIEW, source: "workspace", status: "ok", percent: null, own_key_units: 8500, platform_units: 0 });
  saveSession("tok", 3600, false);
  const el = await mount("/usage");
  expect(el.textContent).toMatch(/uses its own AI key/);
  expect(el.querySelector("[role=progressbar]")).toBeNull();
});

test("B3: someone without audit rights has no menu item and no call is made, even by typing the address", async () => {
  const { gets } = fake(["ai:use", "agent:run"]);
  saveSession("tok", 3600, false);
  const el = await mount("/usage");
  expect(el.textContent).toMatch(/available to workspace admins and owners/);
  expect(Array.from(el.querySelectorAll("nav button")).some((b) => b.textContent.includes("AI usage"))).toBe(false);
  expect(gets.some((u) => u.includes("ai-usage"))).toBe(false);
});
