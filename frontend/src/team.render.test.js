import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const ME = { id: "u1", email: "ann@b.co", full_name: "Ann Lee" };
const people = () => [
  { user_id: "u1", email: "ann@b.co", full_name: "Ann Lee", role: "owner" },
  { user_id: "u2", email: "bob@b.co", full_name: "Bob Ray", role: "admin" },
  { user_id: "u3", email: "cy@b.co", full_name: null, role: "member" },
];

// Fake API. `fail` maps "METHOD path" to [status, detail] to simulate server refusals.
function world({ me = ME, role = "owner", perms = ["*"], fail = {}, extra = {} } = {}) {
  const ws = { id: "w1", name: "Acme", slug: "acme", role, created_at: "2026-01-01T00:00:00", permissions: perms };
  const state = { members: people(), calls: [] };
  global.fetch = jest.fn(async (url, init = {}) => {
    const key = `${init.method || "GET"} ${url}`; const body = init.body ? JSON.parse(init.body) : null;
    state.calls.push({ key, body });
    const reply = (data, status = 200) => ({ ok: status < 400, status, headers: { get: () => null }, json: async () => JSON.parse(JSON.stringify(data)) });   // a copy, like a real response
    if (fail[key]) return reply({ detail: fail[key][1] }, fail[key][0]);
    if (key === "GET /auth/me") return reply(me);
    if (key === "GET /workspaces") return reply([ws]);
    if (key === "GET /workspaces/w1") return reply(ws);
    if (key === "GET /workspaces/w1/members") return reply(state.members);
    if (key === "POST /workspaces/w1/members") { const m = { user_id: "u9", email: body.email, full_name: "New Person", role: body.role }; state.members.push(m); return reply(m, 201); }
    if (key.startsWith("PATCH /workspaces/w1/members/")) { const m = state.members.find((x) => key.endsWith(`/${x.user_id}`)); m.role = body.role; return reply(m); }
    if (key.startsWith("DELETE /workspaces/w1/members/")) { state.members = state.members.filter((x) => !key.endsWith(`/${x.user_id}`)); return { ok: true, status: 204, headers: { get: () => null }, json: async () => null }; }
    if (extra[key]) return reply(typeof extra[key] === "function" ? extra[key]() : extra[key]);
    return reply({ detail: "nope" }, 404);
  });
  return state;
}
async function open(path) {
  saveSession("tok", 3600, false);
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<App />); }); await flush(); await flush();
  return { el, root };
}
const button = (el, text) => [...el.querySelectorAll("button")].find((b) => b.textContent === text);
const buttons = (el, text) => [...el.querySelectorAll("button")].filter((b) => b.textContent === text);
const type = (el, value) => act(async () => { const set = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set; set.call(el, value); el.dispatchEvent(new Event("input", { bubbles: true })); });
const choose = (el, value) => act(async () => { const set = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set; set.call(el, value); el.dispatchEvent(new Event("change", { bubbles: true })); });
const click = (el) => act(async () => { el.dispatchEvent(new MouseEvent("click", { bubbles: true })); });

beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; window.confirm = jest.fn(() => true); });

test("A2: the Team page lists people by name and offers controls only for people the owner may change", async () => {
  world();
  const { el, root } = await open("/team");
  try {
    const rows = [...el.querySelectorAll('[data-testid="member"]')];
    expect(rows).toHaveLength(3);
    expect(rows[0].textContent).toContain("Ann Lee"); expect(rows[0].textContent).toContain("(you)");
    expect(rows[0].querySelector("select")).toBeNull(); expect(rows[0].querySelector("button")).toBeNull();      // not yourself
    expect(rows[1].querySelector("select").value).toBe("admin"); expect(rows[2].textContent).toContain("cy@b.co");
    expect(buttons(el, "Remove")).toHaveLength(2);
    expect(el.textContent).toContain("What each role can do");
  } finally { act(() => root.unmount()); }
});

test("A2: adding someone sends their email and role, then shows them; an unknown email gets a plain explanation", async () => {
  const s = world({ fail: { "POST /workspaces/w1/members": [404, "User not found"] } });
  const { el, root } = await open("/team");
  try {
    await type(el.querySelector("#m-email"), "  new@b.co "); await choose(el.querySelector("#m-role"), "viewer");
    await click(button(el, "Add to team")); await flush();
    expect(el.textContent).toContain("create an account first");
    expect(s.members).toHaveLength(3);
  } finally { act(() => root.unmount()); }
  const s2 = world();
  const second = await open("/team");
  try {
    await type(second.el.querySelector("#m-email"), "  new@b.co "); await choose(second.el.querySelector("#m-role"), "viewer");
    await click(button(second.el, "Add to team")); await flush();
    expect(s2.calls.find((c) => c.key === "POST /workspaces/w1/members").body).toEqual({ email: "new@b.co", role: "viewer" });
    expect(second.el.textContent).toContain("New Person was added as Viewer");
    expect(second.el.querySelectorAll('[data-testid="member"]')).toHaveLength(4);
  } finally { act(() => second.root.unmount()); }
});

test("A2: changing a role sends only the new role; making an owner asks first", async () => {
  const s = world();
  const { el, root } = await open("/team");
  try {
    await choose(el.querySelector('select[aria-label="Role for cy@b.co"]'), "viewer"); await flush();
    expect(s.calls.find((c) => c.key === "PATCH /workspaces/w1/members/u3").body).toEqual({ role: "viewer" });
    expect(window.confirm).not.toHaveBeenCalled();
    window.confirm = jest.fn(() => false);
    await choose(el.querySelector('select[aria-label="Role for Bob Ray"]'), "owner"); await flush();
    expect(window.confirm).toHaveBeenCalled();
    expect(s.calls.filter((c) => c.key.startsWith("PATCH")).length).toBe(1);                // declined: nothing sent
  } finally { act(() => root.unmount()); }
});

test("A2: removing needs a confirmation and says what happens", async () => {
  const s = world();
  const { el, root } = await open("/team");
  try {
    window.confirm = jest.fn(() => false);
    await click(buttons(el, "Remove")[1]); await flush();
    expect(s.calls.some((c) => c.key.startsWith("DELETE"))).toBe(false);
    expect(window.confirm.mock.calls[0][0]).toMatch(/lose access/);
    window.confirm = jest.fn(() => true);
    await click(buttons(el, "Remove")[1]); await flush();
    expect(s.calls.some((c) => c.key === "DELETE /workspaces/w1/members/u3")).toBe(true);
    expect(el.querySelectorAll('[data-testid="member"]')).toHaveLength(2);
  } finally { act(() => root.unmount()); }
});

test("A2: the server's refusal (last owner) is shown in words", async () => {
  world({ fail: { "PATCH /workspaces/w1/members/u3": [409, "A workspace must keep at least one owner"] } });
  const { el, root } = await open("/team");
  try {
    await choose(el.querySelector('select[aria-label="Role for cy@b.co"]'), "admin"); await flush();
    expect(el.querySelector('[role="alert"]').textContent).toBe("A workspace must keep at least one owner");
  } finally { act(() => root.unmount()); }
});

test("A2: an admin cannot touch the owner and cannot hand out the owner role", async () => {
  world({ me: { id: "u2", email: "bob@b.co", full_name: "Bob Ray" }, role: "admin", perms: ["member:*", "workspace:read"] });
  const { el, root } = await open("/team");
  try {
    const rows = [...el.querySelectorAll('[data-testid="member"]')];
    expect(rows[0].querySelector("select")).toBeNull();                                    // the owner
    expect(rows[1].querySelector("select")).toBeNull();                                    // themselves
    const options = [...rows[2].querySelectorAll("option")].map((o) => o.value);
    expect(options).toEqual(["admin", "member", "viewer"]);
    expect([...el.querySelectorAll("#m-role option")].map((o) => o.value)).toEqual(["admin", "member", "viewer"]);
  } finally { act(() => root.unmount()); }
});

test("A2: a viewer sees the team read-only: no add form and no buttons", async () => {
  world({ me: { id: "u3", email: "cy@b.co", full_name: null }, role: "viewer", perms: ["workspace:read"] });
  const { el, root } = await open("/team");
  try {
    expect(el.querySelectorAll('[data-testid="member"]')).toHaveLength(3);
    expect(el.querySelector("#m-email")).toBeNull();
    expect(el.querySelectorAll("select").length).toBe(1);                                  // only the workspace picker in the sidebar
    expect(buttons(el, "Remove")).toHaveLength(0);
  } finally { act(() => root.unmount()); }
});

test("A2: the activity list and the approval inbox show real names", async () => {
  const item = { id: "a1", execution_id: "e1", status: "PENDING", tool_id: "email.send", risk: "high", agent: null, requested_by: "u3", decided_by: null, decided_at: null, reason: null,
    expires_at: "2099-01-01T00:00:00", created_at: "2026-01-01T00:00:00", can_decide: true, input: { to: "x@y.co" } };
  const ev = (id, actor) => ({ id, event_type: "approval.requested", actor, execution_id: "e1", created_at: "2026-01-01T00:00:00", details: {} });
  world({ extra: {
    "GET /workspaces/w1/approvals?limit=50": [item],
    "GET /workspaces/w1/activity?limit=50": [ev("v1", "u1"), ev("v2", "u2"), ev("v3", "u3"), ev("v4", "gone-user"), ev("v5", "system")],
  } });
  const { el, root } = await open("/approvals");
  try {
    expect(el.textContent).toContain("Requested by cy@b.co");
    await click(button(el, "Activity")); await flush();
    const cells = [...el.querySelectorAll("tbody tr")].map((r) => r.lastChild.textContent);
    expect(cells).toEqual(["You", "Bob Ray", "cy@b.co", "A former team member", "The system"]);
  } finally { act(() => root.unmount()); }
});

test("A2: if the team list cannot be loaded, names are not guessed", async () => {
  const ev = { id: "v1", event_type: "approval.requested", actor: "u2", execution_id: "e1", created_at: "2026-01-01T00:00:00", details: {} };
  world({ fail: { "GET /workspaces/w1/members": [500, "x"] }, extra: { "GET /workspaces/w1/approvals?limit=50": [], "GET /workspaces/w1/activity?limit=50": [ev] } });
  const { el, root } = await open("/approvals");
  try {
    await click(button(el, "Activity")); await flush();
    expect(el.querySelector("tbody tr").lastChild.textContent).toBe("A team member");
  } finally { act(() => root.unmount()); }
});
