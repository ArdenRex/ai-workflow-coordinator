import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const POL = { workspace_id: "w1", version: 0, is_default: true, autonomy_level: 3, autonomy_name: "prepare", disabled_tools: [], approval_required_tools: ["c.d"], risk_overrides: {},
  execution_limit: null, escalation: null, approval_routing: {}, auto_execute_tools: [], auto_execute_max_risk: "low" };

function fake(perms, putResult) {
  const ws = { id: "w1", name: "Acme", slug: "acme", role: "admin", created_at: "2026-01-01T00:00:00", permissions: perms };
  const routes = { "GET /auth/me": { id: "u1", email: "a@b.co", full_name: "Ann" }, "GET /workspaces": [ws], "GET /workspaces/w1": ws, "GET /workspaces/w1/policy": POL,
    "GET /workspaces/w1/approvals?limit=50": [] };
  const puts = [];
  global.fetch = jest.fn(async (url, init = {}) => {
    const m = init.method || "GET";
    if (m === "PUT") { puts.push(JSON.parse(init.body)); return putResult ? putResult(puts) : { ok: true, status: 200, headers: { get: () => null }, json: async () => ({ ...POL, version: 1, is_default: false }) }; }
    const body = routes[`${m} ${url}`];
    return { ok: body !== undefined, status: body !== undefined ? 200 : 404, headers: { get: () => null }, json: async () => body ?? { detail: "nope" } };
  });
  return puts;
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
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; });

test("A5: an admin sees AI rules in the sidebar, picks level 5 and saves with the safeguards and the untouched per-action list", async () => {
  const puts = fake(["policy:read", "policy:update"]);
  saveSession("tok", 3600, false);
  const el = await mount("/policy");
  expect(el.textContent).toContain("AI rules");
  expect(el.textContent).toContain("safe defaults apply");
  expect(el.textContent).toContain("1 always ask first");
  expect(btn(el, "Save rules").disabled).toBe(true);
  await click(el.querySelectorAll('input[name="level"]')[4]);
  expect(el.querySelector("#cap-max")).not.toBeNull();
  await click(btn(el, "Save rules"));
  expect(puts).toHaveLength(1);
  expect(puts[0]).toMatchObject({ expected_version: 0, autonomy_level: 5, approval_required_tools: ["c.d"], approval_routing: { high: "owner" } });
  expect(puts[0].execution_limit).toEqual({ max_executions: 100, window_seconds: 86400 });
  expect(puts[0].escalation).toEqual({ threshold: 5, window_seconds: 3600 });
  expect(el.textContent).toContain("Saved.");
});

test("A5: a bad number blocks the save and explains why", async () => {
  const puts = fake(["policy:read", "policy:update"]);
  saveSession("tok", 3600, false);
  const el = await mount("/policy");
  await click(el.querySelectorAll('input[name="level"]')[3]);
  await act(async () => { const i = el.querySelector("#cap-max"); const set = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set; set.call(i, "0"); i.dispatchEvent(new Event("input", { bubbles: true })); });
  expect(el.textContent).toContain("whole number from 1 to 100000");
  expect(btn(el, "Save rules").disabled).toBe(true);
  expect(puts).toHaveLength(0);
});

test("A5: a stale version shows a plain message and reloads the latest rules", async () => {
  fake(["policy:read", "policy:update"], () => ({ ok: false, status: 409, headers: { get: () => null }, json: async () => ({ detail: { code: "version_conflict", message: "x" } }) }));
  saveSession("tok", 3600, false);
  const el = await mount("/policy");
  await click(el.querySelectorAll('input[name="level"]')[1]);
  await click(btn(el, "Save rules"));
  await flush();
  expect(el.textContent).toContain("Someone else changed these rules");
  expect(global.fetch.mock.calls.filter((c) => c[0] === "/workspaces/w1/policy" && (c[1] || {}).method !== "PUT").length).toBeGreaterThanOrEqual(2);
});

test("A5: a person with read-only rights sees the rules but cannot change them; no rights means no menu entry and no call", async () => {
  fake(["policy:read"]);
  saveSession("tok", 3600, false);
  let el = await mount("/policy");
  expect(el.textContent).toContain("only an admin or owner can change them");
  expect(btn(el, "Save rules")).toBeUndefined();
  expect(el.querySelector('input[name="level"]').disabled).toBe(true);
  document.body.innerHTML = "";
  fake([]);
  el = await mount("/policy");
  expect(Array.from(el.querySelectorAll("nav button")).some((b) => b.textContent.startsWith("AI rules"))).toBe(false);
  expect(el.textContent).toContain("managed by workspace admins and owners");
  expect(global.fetch.mock.calls.some((c) => /\/policy/.test(c[0]))).toBe(false);
});
