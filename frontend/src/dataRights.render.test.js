import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const ME = { id: "u1", email: "ann@b.co", full_name: "Ann Lee" };

function world({ role = "owner", perms = ["*"], fail = {}, workspaces } = {}) {
  let list = workspaces || [{ id: "w1", name: "Acme Corp", slug: "acme", role, created_at: "2026-01-01T00:00:00" }];
  const calls = [];
  global.fetch = jest.fn(async (url, init = {}) => {
    const key = `${init.method || "GET"} ${url}`; calls.push({ key, body: init.body ? JSON.parse(init.body) : null });
    const reply = (data, status = 200) => ({ ok: status < 400, status, headers: { get: () => null }, json: async () => JSON.parse(JSON.stringify(data)) });
    if (fail[key]) return reply({ detail: fail[key][1] }, fail[key][0]);
    if (key === "GET /auth/me") return reply(ME);
    if (key === "GET /auth/me/export") return reply({ meta: { truncated: [] }, profile: { email: "ann@b.co" } });
    if (key === "GET /auth/activity?limit=50") return reply([]);
    if (key === "GET /workspaces") return reply(list);
    if (key === "GET /workspaces/w1") return reply({ ...list[0], permissions: perms });
    if (key === "GET /workspaces/w1/export") return reply({ meta: { truncated: ["system_events"] }, workspace: { id: "w1" } });
    if (key === "DELETE /auth/me") return { ok: true, status: 204, headers: { get: () => null }, json: async () => null };
    if (key === "DELETE /workspaces/w1") { list = []; return { ok: true, status: 204, headers: { get: () => null }, json: async () => null }; }
    return reply([]);
  });
  return calls;
}
async function open() {
  saveSession("tok", 3600, false);
  window.history.pushState({}, "", "/account");
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<App />); }); await flush(); await flush();
  return { el, root };
}
const btn = (el, text) => [...el.querySelectorAll("button")].find((b) => b.textContent.startsWith(text));
const click = (b) => act(async () => { b.dispatchEvent(new MouseEvent("click", { bubbles: true })); });
const type = (input, value) => act(async () => {
  Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set.call(input, value);
  input.dispatchEvent(new Event("input", { bubbles: true }));
});

let saved;
beforeEach(() => {
  window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = "";
  saved = [];
  global.URL.createObjectURL = jest.fn(() => "blob:x"); global.URL.revokeObjectURL = jest.fn();
  HTMLAnchorElement.prototype.click = function () { saved.push(this.download); };
});

test("B2: Download my data saves a dated JSON file", async () => {
  const calls = world();
  const { el, root } = await open();
  try {
    await click(btn(el, "Download my data")); await flush();
    expect(calls.map((c) => c.key)).toContain("GET /auth/me/export");
    expect(saved).toHaveLength(1); expect(saved[0]).toMatch(/^my-data-\d{4}-\d{2}-\d{2}\.json$/);
    expect(el.querySelector('[data-testid="data-note"]').textContent).toBe("Downloaded.");
  } finally { act(() => root.unmount()); }
});

test("B2: deleting the account needs the password, shows a refusal plainly, and on success returns to sign-in with a notice", async () => {
  let calls = world({ fail: { "DELETE /auth/me": [409, "You are the only owner of: Acme Corp. Make someone else an owner, or delete the workspace, then try again."] } });
  let { el, root } = await open();
  try {
    await click(btn(el, "Delete my account…"));
    const del = btn(el, "Delete my account for good");
    expect(del.disabled).toBe(true);
    await type(el.querySelector("#del-pw"), "my-password-1");
    expect(btn(el, "Delete my account for good").disabled).toBe(false);
    await click(btn(el, "Delete my account for good")); await flush();
    expect(el.querySelector('[data-testid="data-note"]').textContent).toContain("only owner of: Acme Corp");
    expect(el.querySelector("h1").textContent).toBe("Account");                                     // still signed in
    expect(calls.find((c) => c.key === "DELETE /auth/me").body).toEqual({ password: "my-password-1" });
  } finally { act(() => root.unmount()); }

  document.body.innerHTML = ""; calls = world();
  ({ el, root } = await open());
  try {
    await click(btn(el, "Delete my account…")); await type(el.querySelector("#del-pw"), "my-password-1");
    await click(btn(el, "Delete my account for good")); await flush(); await flush();
    expect(el.textContent).toContain("Welcome back"); expect(el.textContent).toContain("Your account was deleted.");
    expect(window.sessionStorage.getItem("aceden_ai_os_session")).toBeNull();
  } finally { act(() => root.unmount()); }
});

test("B2: only an owner sees the workspace section; the delete needs the exact name and password, then the app moves on", async () => {
  world({ role: "admin", perms: ["approval:*", "workspace:update"] });
  let { el, root } = await open();
  try { expect(btn(el, "Download workspace data")).toBeUndefined(); expect(btn(el, "Delete this workspace…")).toBeUndefined(); } finally { act(() => root.unmount()); }

  document.body.innerHTML = ""; const calls = world();
  ({ el, root } = await open());
  try {
    await click(btn(el, "Download workspace data")); await flush();
    expect(saved[0]).toMatch(/^workspace-acme-corp-\d{4}-\d{2}-\d{2}\.json$/);
    expect(el.querySelector('[data-testid="data-note"]').textContent).toContain("system_events");
    await click(btn(el, "Delete this workspace…"));
    const go = () => btn(el, "Delete workspace for good");
    await type(el.querySelector("#del-ws-pw"), "my-password-1");
    expect(go().disabled).toBe(true);                                                              // name not typed yet
    await type(el.querySelector("#del-name"), "acme corp"); expect(go().disabled).toBe(true);      // wrong case
    await type(el.querySelector("#del-name"), "Acme Corp"); expect(go().disabled).toBe(false);
    await click(go()); await flush(); await flush();
    expect(calls.find((c) => c.key === "DELETE /workspaces/w1").body).toEqual({ password: "my-password-1", confirm_name: "Acme Corp" });
    expect(el.textContent).toContain("Create");                                                    // no workspace left: the app offers to create one
  } finally { act(() => root.unmount()); }
});
