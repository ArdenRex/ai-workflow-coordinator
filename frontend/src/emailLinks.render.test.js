import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const T = "abcdefghijklmnopqrstuvwxyz0123456789_-ABCDE";

// Fake API. `routes` maps "METHOD path" to [status, body] (or a function returning it).
function world({ me = { id: "u1", email: "ann@b.co", full_name: "Ann", email_verified: true }, role = "owner", perms = ["*"], routes = {} } = {}) {
  const ws = { id: "w1", name: "Acme", slug: "acme", role, created_at: "2026-01-01T00:00:00", permissions: perms };
  const calls = [];
  const reply = (data, status = 200) => ({ ok: status < 400, status, headers: { get: () => null }, json: async () => JSON.parse(JSON.stringify(data)) });
  global.fetch = jest.fn(async (url, init = {}) => {
    const key = `${init.method || "GET"} ${url}`; const body = init.body ? JSON.parse(init.body) : null;
    calls.push({ key, body });
    if (routes[key]) { const r = typeof routes[key] === "function" ? routes[key](body) : routes[key]; return reply(r[1], r[0]); }
    if (key === "GET /auth/me") return reply(me);
    if (key === "GET /workspaces") return reply([ws]);
    if (key === "GET /workspaces/w1") return reply(ws);
    if (key === "GET /workspaces/w1/members") return reply([{ user_id: "u1", email: "ann@b.co", full_name: "Ann", role: "owner" }]);
    return reply({ detail: "nope" }, 404);
  });
  return calls;
}
async function open(path, { signedIn = true } = {}) {
  if (signedIn) saveSession("tok", 3600, false);
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<App />); }); await flush(); await flush();
  return { el, root };
}
const button = (el, text) => [...el.querySelectorAll("button")].find((b) => b.textContent === text);
const click = (el) => act(async () => { el.dispatchEvent(new MouseEvent("click", { bubbles: true })); });
const type = (el, value) => act(async () => { const set = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set; set.call(el, value); el.dispatchEvent(new Event("input", { bubbles: true })); });
const submit = (el) => act(async () => { el.querySelector("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });

beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; });

test("the confirmation link works without signing in, uses the token once and removes it from the address bar", async () => {
  const calls = world({ routes: { "POST /auth/verify-email": [204, null] } });
  const { el, root } = await open(`/verify-email#token=${T}`, { signedIn: false });
  try {
    expect(calls).toEqual([{ key: "POST /auth/verify-email", body: { token: T } }]);
    expect(el.textContent).toContain("Your email address is confirmed");
    expect(window.location.hash).toBe("");
    expect(window.location.pathname).toBe("/verify-email");
  } finally { act(() => root.unmount()); }
});

test("an incomplete or refused confirmation link says so and offers a way back", async () => {
  let calls = world();
  let r = await open("/verify-email", { signedIn: false });
  expect(calls).toEqual([]);                                             // no token: no request at all
  expect(r.el.textContent).toContain("not complete");
  act(() => r.root.unmount()); document.body.innerHTML = "";
  calls = world({ routes: { "POST /auth/verify-email": [400, { detail: "This confirmation link is invalid or has expired. Request a new one." }] } });
  r = await open(`/verify-email#token=${T}`, { signedIn: false });
  expect(r.el.textContent).toContain("invalid or has expired");
  expect(r.el.querySelector("a.btn").getAttribute("href")).toBe("/");
  act(() => r.root.unmount());
});

test("an invitation link while signed out shows sign-in first and makes no invitation request", async () => {
  const calls = world();
  const { el, root } = await open(`/accept-invite#token=${T}`, { signedIn: false });
  try {
    expect(calls.filter((c) => c.key.includes("invites"))).toEqual([]);
    expect(el.textContent).not.toContain("Team invitation");
    expect(window.location.hash).toBe(`#token=${T}`);                    // kept, so it survives sign-in
  } finally { act(() => root.unmount()); }
});

test("a signed-in invitee sees the offer, joins, and the link leaves the address bar", async () => {
  const calls = world({ routes: {
    "POST /invites/preview": [200, { workspace_name: "Acme Co", role: "viewer" }],
    "POST /invites/accept": [200, { workspace_id: "w1", role: "viewer" }] } });
  const { el, root } = await open(`/accept-invite#token=${T}`);
  try {
    expect(el.textContent).toContain("Acme Co"); expect(el.textContent).toContain("Viewer");
    await click(button(el, "Join workspace")); await flush();
    expect(calls.filter((c) => c.key.includes("/invites/")).map((c) => c.key)).toEqual(["POST /invites/preview", "POST /invites/accept"]);
    expect(calls.find((c) => c.key === "POST /invites/accept").body).toEqual({ token: T });
    expect(el.textContent).toContain("You joined Acme Co");
    expect(window.location.hash).toBe("");
  } finally { act(() => root.unmount()); }
});

test("an unconfirmed invitee is told to confirm first and can ask for the email, keeping the link", async () => {
  const calls = world({ me: { id: "u2", email: "bob@b.co", full_name: null, email_verified: false }, routes: {
    "POST /invites/preview": [403, { detail: "Confirm your email address first, then open the invitation again." }],
    "POST /auth/verify-email/request": [202, { detail: "If a confirmation email can be sent, it is on its way." }] } });
  const { el, root } = await open(`/accept-invite#token=${T}`);
  try {
    expect(el.textContent).toContain("Confirm your email address first");
    expect(window.location.hash).toBe(`#token=${T}`);
    await click(button(el, "Send me a confirmation link")); await flush();
    expect(calls.some((c) => c.key === "POST /auth/verify-email/request")).toBe(true);
    expect(el.textContent).toContain("is on its way");
    expect(calls.some((c) => c.key === "POST /invites/accept")).toBe(false);
  } finally { act(() => root.unmount()); }
});

test("a wrong, expired or revoked invitation shows the server's plain sentence and drops the link", async () => {
  world({ routes: { "POST /invites/preview": [400, { detail: "This invitation is invalid, has expired, or was sent to a different address." }] } });
  const { el, root } = await open(`/accept-invite#token=${T}`);
  try {
    expect(el.textContent).toContain("was sent to a different address");
    expect(button(el, "Join workspace")).toBeUndefined();
    expect(window.location.hash).toBe("");
  } finally { act(() => root.unmount()); }
});

test("the Team page sends an invitation, lists it as waiting, and can revoke it", async () => {
  let pending = [];
  const calls = world({ routes: {
    "GET /workspaces/w1/invites": () => [200, pending],
    "POST /workspaces/w1/invites": (b) => { pending = [{ id: "i1", email: b.email, role: b.role, created_at: "x", expires_at: "y" }]; return [201, pending[0]]; },
    "DELETE /workspaces/w1/invites/i1": () => { pending = []; return [200, {}]; } } });
  const { el, root } = await open("/team");
  try {
    await type(el.querySelector("#i-email"), "  new@b.co ");
    await submit({ querySelector: () => el.querySelector("#i-email").closest("form") });
    await flush();
    expect(calls.find((c) => c.key === "POST /workspaces/w1/invites").body).toEqual({ email: "new@b.co", role: "member" });
    expect(el.textContent).toContain("An invitation was emailed to new@b.co");
    expect(el.querySelectorAll('[data-testid="invite"]')).toHaveLength(1);
    await click(button(el, "Revoke")); await flush();
    expect(calls.some((c) => c.key === "DELETE /workspaces/w1/invites/i1")).toBe(true);
    expect(el.querySelectorAll('[data-testid="invite"]')).toHaveLength(0);
  } finally { act(() => root.unmount()); }
});

test("when email is not set up the invite form says what to do instead", async () => {
  world({ routes: { "POST /workspaces/w1/invites": [503, { detail: "Invitations by email are not available right now." }] } });
  const { el, root } = await open("/team");
  try {
    await type(el.querySelector("#i-email"), "new@b.co");
    await submit({ querySelector: () => el.querySelector("#i-email").closest("form") });
    await flush();
    expect(el.textContent).toContain("add them directly below");
  } finally { act(() => root.unmount()); }
});

test("a viewer without the team permission never sees the invite form or asks for invitations", async () => {
  const calls = world({ role: "viewer", perms: ["workspace:read"] });
  const { el, root } = await open("/team");
  try {
    expect(el.textContent).toContain("People in");
    expect(el.querySelector("#i-email")).toBeNull();
    expect(calls.some((c) => c.key.includes("/invites"))).toBe(false);
  } finally { act(() => root.unmount()); }
});

test("the Account page offers a confirmation email only while the address is unconfirmed", async () => {
  const calls = world({ me: { id: "u1", email: "ann@b.co", full_name: "Ann", email_verified: false },
    routes: { "POST /auth/verify-email/request": [202, { detail: "If a confirmation email can be sent, it is on its way." }], "GET /auth/activity?limit=50": [200, []] } });
  let r = await open("/account");
  expect(r.el.textContent).toContain("not confirmed yet");
  await click(button(r.el, "Send confirmation email")); await flush();
  expect(calls.some((c) => c.key === "POST /auth/verify-email/request")).toBe(true);
  expect(r.el.textContent).toContain("is on its way");
  act(() => r.root.unmount()); document.body.innerHTML = "";
  world({ routes: { "GET /auth/activity?limit=50": [200, []] } });
  r = await open("/account");
  expect(r.el.textContent).toContain("Your email address is confirmed");
  expect(button(r.el, "Send confirmation email")).toBeUndefined();
  act(() => r.root.unmount());
});

test("C10: the Account page shows the two email switches, saves a toggle, and keeps payment emails out of the choices", async () => {
  let state = { email_approvals: true, email_usage: true };
  const calls = world({ routes: { "GET /auth/activity?limit=50": [200, []], "GET /auth/email-preferences": () => [200, state],
    "PUT /auth/email-preferences": (body) => { state = { ...state, ...body }; return [200, state]; } } });
  const r = await open("/account");
  try {
    const boxes = [...r.el.querySelectorAll('input[type="checkbox"]')];
    expect(boxes.length).toBe(2); expect(boxes.every((b) => b.checked)).toBe(true);
    expect(r.el.textContent).toContain("Payment problems are always emailed to workspace owners");
    await act(async () => { boxes[1].click(); }); await flush();
    const put = calls.find((c) => c.key === "PUT /auth/email-preferences");
    expect(put).toBeTruthy(); expect(put.body).toEqual({ email_usage: false });        // only the switch that changed
    expect([...r.el.querySelectorAll('input[type="checkbox"]')].map((b) => b.checked)).toEqual([true, false]);
  } finally { act(() => r.root.unmount()); }
});

test("C10: a failed load or save shows a plain message and the rest of Account still works", async () => {
  const calls = world({ routes: { "GET /auth/activity?limit=50": [200, []] } });           // preferences route missing -> 404
  let r = await open("/account");
  expect(r.el.textContent).toContain("Could not load your email settings");
  expect(r.el.querySelectorAll('input[type="checkbox"]').length).toBe(0);
  expect(r.el.textContent).toContain("Change password");
  act(() => r.root.unmount()); document.body.innerHTML = "";
  world({ routes: { "GET /auth/activity?limit=50": [200, []], "GET /auth/email-preferences": [200, { email_approvals: true, email_usage: true }], "PUT /auth/email-preferences": [503, { detail: "Try again in a moment." }] } });
  r = await open("/account");
  await act(async () => { r.el.querySelector('input[type="checkbox"]').click(); }); await flush();
  expect(r.el.textContent).toContain("Try again in a moment");
  expect(r.el.querySelector('input[type="checkbox"]').checked).toBe(true);                 // unchanged: the save failed
  act(() => r.root.unmount());
});

test("C12: an unconfirmed person is nudged on every page but Account, and the button opens Account", async () => {
  world({ me: { id: "u1", email: "ann@b.co", full_name: "Ann", email_verified: false, email_confirmation_required: true },
    routes: { "GET /auth/activity?limit=50": [200, []], "GET /auth/email-preferences": [200, { email_approvals: true, email_usage: true }] } });
  let r = await open("/team");
  try {
    const banner = r.el.querySelector('[data-testid="confirm-banner"]');
    expect(banner).toBeTruthy(); expect(banner.textContent).toContain("confirm your email address");
    await click(button(banner, "Confirm now")); await flush();
    expect(r.el.querySelector('[data-testid="confirm-banner"]')).toBeNull();        // on Account the card itself explains
    expect(r.el.textContent).toContain("Your email address is not confirmed yet");
  } finally { act(() => r.root.unmount()); }
});

test("C12: no nudge for a confirmed person or when the server is not enforcing", async () => {
  world({ me: { id: "u1", email: "ann@b.co", full_name: "Ann", email_verified: true, email_confirmation_required: false } });
  let r = await open("/team");
  expect(r.el.querySelector('[data-testid="confirm-banner"]')).toBeNull();
  act(() => r.root.unmount()); document.body.innerHTML = "";
  world({ me: { id: "u1", email: "ann@b.co", full_name: "Ann", email_verified: false, email_confirmation_required: false } });   // email off or setting off
  r = await open("/team");
  expect(r.el.querySelector('[data-testid="confirm-banner"]')).toBeNull();
  act(() => r.root.unmount());
});
