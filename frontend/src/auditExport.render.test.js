import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const ME = { id: "u1", email: "ann@b.co", full_name: "Ann Lee" };

function world({ perms = ["*"], role = "owner", fail = {}, events, truncated = false } = {}) {
  const bodies = [];
  const ws = { id: "w1", name: "Acme Co", slug: "acme", role, created_at: "2026-01-01T00:00:00", permissions: perms };
  const calls = [];
  const rows = events || [{ id: "e1", event_type: "approval.approved", actor: "u1", execution_id: "x1", created_at: "2026-11-10T08:30:00", details: { tool_id: "notes.task.update", risk: "medium" } }];
  global.fetch = jest.fn(async (url, init = {}) => {
    const key = `${init.method || "GET"} ${url}`; calls.push(key);
    const reply = (data, status = 200) => ({ ok: status < 400, status, headers: { get: () => null }, json: async () => JSON.parse(JSON.stringify(data)) });
    if (fail[key]) return reply({ detail: fail[key][1] }, fail[key][0]);
    if (key === "GET /auth/me") return reply(ME);
    if (key === "GET /workspaces") return reply([ws]);
    if (key === "GET /workspaces/w1") return reply(ws);
    if (key === "GET /workspaces/w1/members") return reply([{ user_id: "u1", email: "ann@b.co", full_name: "Ann Lee", role: "owner" }]);
    if (key === "POST /workspaces/w1/activity/export") { bodies.push(JSON.parse(init.body)); return reply({ events: rows, count: rows.length, truncated: !!truncated }); }
    if (key.startsWith("GET /workspaces/w1/activity")) return reply(rows);
    if (key.startsWith("GET /workspaces/w1/approvals")) return reply([]);
    if (key.startsWith("GET /workspaces/w1/plans")) return reply([]);
    return reply({ detail: "nope" }, 404);
  });
  return { calls, bodies };
}
async function open() {
  saveSession("tok", 3600, false);
  window.history.pushState({}, "", "/approvals");
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<App />); }); await flush(); await flush();
  return { el, root };
}
const byText = (el, text) => [...el.querySelectorAll("button")].find((b) => b.textContent === text);
const click = (el) => act(async () => { el.dispatchEvent(new MouseEvent("click", { bubbles: true })); });

let saved;
beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = "";
  saved = { blobs: [], names: [] };
  global.URL.createObjectURL = jest.fn((b) => { saved.blobs.push(b); return "blob:x"; });
  global.URL.revokeObjectURL = jest.fn();
  HTMLAnchorElement.prototype.click = function () { saved.names.push(this.download); };
});

test("C7: Download as CSV asks the export endpoint (no dates = no filter) and saves a named CSV file", async () => {
  const s = world();
  const { el, root } = await open();
  try {
    await click(byText(el, "Activity"));
    await click(byText(el, "Download as CSV"));
    await flush();
    expect(s.calls).toContain("POST /workspaces/w1/activity/export"); expect(s.bodies[0]).toEqual({});
    expect(saved.names).toHaveLength(1); expect(saved.names[0]).toMatch(/^activity-acme-co-\d{4}-\d{2}-\d{2}\.csv$/);
    expect(saved.blobs[0].size).toBeGreaterThan(50);
    expect(el.querySelector('[data-testid="export-notice"]').textContent).toBe("Downloaded 1 event.");
  } finally { act(() => root.unmount()); }
});

test("C7: a truncated export says so, and a failed export shows a plain error and saves nothing", async () => {
  world({ truncated: true });
  let r = await open();
  try {
    await click(byText(r.el, "Activity")); await click(byText(r.el, "Download as CSV")); await flush();
    expect(r.el.querySelector('[data-testid="export-notice"]').textContent).toContain("choose fewer days");
  } finally { act(() => r.root.unmount()); }

  document.body.innerHTML = ""; saved.names = [];
  world({ fail: { "POST /workspaces/w1/activity/export": [500, "boom"] } });
  r = await open();
  try {
    await click(byText(r.el, "Activity")); await click(byText(r.el, "Download as CSV")); await flush();
    expect(r.el.querySelector('[data-testid="export-notice"]').textContent).toContain("Something went wrong");
    expect(saved.names).toHaveLength(0);
  } finally { act(() => r.root.unmount()); }
});

const setDate = (el, label, value) => act(async () => {
  const i = el.querySelector(`input[aria-label="${label}"]`);
  Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value").set.call(i, value);
  i.dispatchEvent(new Event("input", { bubbles: true }));
});

test("C7: chosen dates are sent as the range and named in the file; a reversed range blocks the button", async () => {
  const s = world();
  const { el, root } = await open();
  try {
    await click(byText(el, "Activity"));
    await setDate(el, "From date", "2026-03-10"); await setDate(el, "To date", "2026-03-12");
    await click(byText(el, "Download as CSV")); await flush();
    expect(s.bodies[0]).toEqual({ start: "2026-03-10", end: "2026-03-12" });
    expect(saved.names[0]).toBe("activity-acme-co-2026-03-10_to_2026-03-12.csv");
    await setDate(el, "To date", "2026-03-01");
    expect(byText(el, "Download as CSV").disabled).toBe(true);
    expect(el.textContent).toContain("The end date must not be before the start date.");
  } finally { act(() => root.unmount()); }
});

test("A8: people without audit rights get no Activity tab and so no export", async () => {
  const s = world({ role: "member", perms: ["approvals:read"] });
  const { el, root } = await open();
  try {
    expect(byText(el, "Activity")).toBeUndefined(); expect(byText(el, "Download as CSV")).toBeUndefined();
    expect(s.calls.some((c) => c.includes("/activity"))).toBe(false);
  } finally { act(() => root.unmount()); }
});
