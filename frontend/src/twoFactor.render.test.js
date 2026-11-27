import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });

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

const ME = { id: "u1", email: "ann@b.co", full_name: "Ann", email_verified: true };
const field = (el, id) => el.querySelector("#" + id);

async function fillLogin(el, email = "ann@b.co", pw = "Correct-Horse-9!") {
  await type(field(el, "email"), email); await type(field(el, "pw"), pw); await submit(el);
  await flush();
}

test("C16: a correct password with two-factor on asks for a code and makes NO session until the code is right", async () => {
  const calls = world({ routes: {
    "POST /auth/login": [200, { mfa_required: true, mfa_token: "challenge-1", expires_in: 300 }],
    "POST /auth/login/mfa": [200, { access_token: "real-token", token_type: "bearer", expires_in: 3600 }],
    "GET /auth/mfa": [200, { enabled: true, pending: false, backup_codes_remaining: 10 }] } });
  const { el, root } = await open("/", { signedIn: false });
  try {
    await fillLogin(el);
    expect(el.textContent).toContain("Two-factor sign-in");
    expect(window.sessionStorage.length + window.localStorage.length).toBe(0);         // nothing stored yet
    expect(calls.some((c) => c.key === "GET /auth/me")).toBe(false);
    await type(field(el, "mfa-code"), "123456"); await submit(el); await flush(); await flush();
    const post = calls.find((c) => c.key === "POST /auth/login/mfa");
    expect(post.body).toEqual({ mfa_token: "challenge-1", code: "123456" });
    expect(calls.some((c) => c.key === "GET /auth/me")).toBe(true);
    expect(window.sessionStorage.length + window.localStorage.length).toBeGreaterThan(0);
    expect(el.textContent).not.toContain("Verify and sign in");
  } finally { act(() => root.unmount()); }
});

test("C16: a wrong code shows the server's sentence and stays on the code step; Back returns to a clean sign-in", async () => {
  world({ routes: { "POST /auth/login": [200, { mfa_required: true, mfa_token: "c", expires_in: 300 }],
    "POST /auth/login/mfa": [401, { detail: "That code is not valid" }] } });
  const { el, root } = await open("/", { signedIn: false });
  try {
    await fillLogin(el);
    await type(field(el, "mfa-code"), "000000"); await submit(el); await flush();
    expect(el.textContent).toContain("That code is not valid"); expect(field(el, "mfa-code")).toBeTruthy();
    expect(window.sessionStorage.length + window.localStorage.length).toBe(0);
    const back = [...el.querySelectorAll("a")].find((a) => a.textContent === "Back to sign in");
    await click(back);
    expect(field(el, "mfa-code")).toBeNull(); expect(field(el, "pw").value).toBe("");   // the password is not kept
  } finally { act(() => root.unmount()); }
});

test("C16: a plain account (no two-factor) still signs straight in", async () => {
  const calls = world({ routes: { "POST /auth/login": [200, { access_token: "t", token_type: "bearer", expires_in: 3600 }] } });
  const { el, root } = await open("/", { signedIn: false });
  try {
    await fillLogin(el); await flush();
    expect(calls.some((c) => c.key === "GET /auth/me")).toBe(true);
    expect(field(el, "mfa-code")).toBeNull();
  } finally { act(() => root.unmount()); }
});

test("C16: the code step has a disabled button until something is typed and accepts backup-code text", async () => {
  const calls = world({ routes: { "POST /auth/login": [200, { mfa_required: true, mfa_token: "c", expires_in: 300 }],
    "POST /auth/login/mfa": [200, { access_token: "t", token_type: "bearer", expires_in: 3600 }] } });
  const { el, root } = await open("/", { signedIn: false });
  try {
    await fillLogin(el);
    expect(button(el, "Verify and sign in").disabled).toBe(true);
    await type(field(el, "mfa-code"), "ABCDE-FGHJK"); expect(button(el, "Verify and sign in").disabled).toBe(false);
    await submit(el); await flush();
    expect(calls.find((c) => c.key === "POST /auth/login/mfa").body.code).toBe("ABCDE-FGHJK");
  } finally { act(() => root.unmount()); }
});

function accountWorld(extra = {}) {
  let st = { enabled: false, pending: false, backup_codes_remaining: 0 };
  const routes = {
    "GET /auth/activity?limit=50": [200, []], "GET /auth/email-preferences": [200, { email_approvals: true, email_usage: true }],
    "GET /auth/mfa": () => [200, st],
    "POST /auth/mfa/setup": (b) => (b.password === "good-pass-123" ? [200, { secret: "ABCDEFGHIJKLMNOP", otpauth_uri: "otpauth://totp/X:ann?secret=ABCDEFGHIJKLMNOP" }] : [403, { detail: "Current password is incorrect" }]),
    "POST /auth/mfa/enable": (b) => { if (b.code !== "654321") return [400, { detail: "That code is not valid" }]; st = { enabled: true, pending: false, backup_codes_remaining: 10 }; return [200, { backup_codes: ["AAAAA-BBBBB", "CCCCC-DDDDD"] }]; },
    "POST /auth/mfa/disable": (b) => { st = { enabled: false, pending: false, backup_codes_remaining: 0 }; return [204, {}]; },
    "POST /auth/mfa/backup-codes": () => [200, { backup_codes: ["NEWNE-WCODE"] }],
    ...extra };
  return { calls: world({ routes }), setState: (s) => { st = s; } };
}

test("C16: turning it on needs the password, shows the key, then the backup codes once", async () => {
  const { calls } = accountWorld();
  const { el, root } = await open("/account");
  try {
    const card = () => el.querySelector('[data-testid="two-factor"]');
    await click(button(card(), "Turn on two-factor sign-in"));
    await type(field(el, "mfa-pw"), "wrong-pass"); await click(button(card(), "Continue")); await flush();
    expect(card().textContent).toContain("Current password is incorrect"); expect(el.querySelector('[data-testid="mfa-secret"]')).toBeNull();
    await type(field(el, "mfa-pw"), "good-pass-123"); await click(button(card(), "Continue")); await flush();
    expect(calls.filter((c) => c.key === "POST /auth/mfa/setup").pop().body).toEqual({ password: "good-pass-123" });
    expect(el.querySelector('[data-testid="mfa-secret"]').textContent).toBe("ABCD EFGH IJKL MNOP");     // grouped for typing
    await type(field(el, "mfa-first"), "111111"); await click(button(card(), "Confirm and turn on")); await flush();
    expect(card().textContent).toContain("That code is not valid"); expect(el.querySelector('[data-testid="backup-codes"]')).toBeNull();
    await type(field(el, "mfa-first"), "654321"); await click(button(card(), "Confirm and turn on")); await flush();
    expect(el.querySelector('[data-testid="backup-codes"]').textContent).toBe("AAAAA-BBBBB\nCCCCC-DDDDD");
    expect(card().textContent).toContain("shown only this time");
    await click(button(card(), "I have saved them")); await flush();
    expect(el.querySelector('[data-testid="backup-codes"]')).toBeNull();                                  // gone after dismissal
    expect(card().textContent).toContain("Two-factor sign-in is on") && expect(card().textContent).toContain("Backup codes left: 10");
  } finally { act(() => root.unmount()); }
});

test("C16: turning it off needs the password and a code; new backup codes replace the shown ones", async () => {
  const { calls, setState } = accountWorld();
  setState({ enabled: true, pending: false, backup_codes_remaining: 7 });
  const { el, root } = await open("/account");
  try {
    const card = () => el.querySelector('[data-testid="two-factor"]');
    expect(card().textContent).toContain("Backup codes left: 7");
    await click(button(card(), "Turn off or make new backup codes"));
    expect(button(card(), "Turn off two-factor").disabled).toBe(true);                                     // both fields are required
    expect(button(card(), "New backup codes").disabled).toBe(true);
    await type(field(el, "mfa-pw2"), "good-pass-123"); await type(field(el, "mfa-code2"), "654321");
    await click(button(card(), "New backup codes")); await flush();
    expect(calls.find((c) => c.key === "POST /auth/mfa/backup-codes").body).toEqual({ password: "good-pass-123", code: "654321" });
    expect(el.querySelector('[data-testid="backup-codes"]').textContent).toBe("NEWNE-WCODE");
    await click(button(card(), "I have saved them")); await flush();
    await click(button(card(), "Turn off or make new backup codes"));
    await type(field(el, "mfa-pw2"), "good-pass-123"); await type(field(el, "mfa-code2"), "654321");
    await click(button(card(), "Turn off two-factor")); await flush();
    expect(calls.find((c) => c.key === "POST /auth/mfa/disable").body).toEqual({ password: "good-pass-123", code: "654321" });
    expect(card().textContent).toContain("Two-factor sign-in is off."); expect(button(card(), "Turn on two-factor sign-in")).toBeTruthy();
  } finally { act(() => root.unmount()); }
});

test("C16: if the settings cannot load, the card says so and the rest of Account still works", async () => {
  world({ routes: { "GET /auth/activity?limit=50": [200, []], "GET /auth/email-preferences": [200, { email_approvals: true, email_usage: true }] } });   // /auth/mfa -> 404
  const { el, root } = await open("/account");
  try {
    expect(el.textContent).toContain("Could not load your two-factor settings");
    expect(el.textContent).toContain("Change password");
  } finally { act(() => root.unmount()); }
});

test("C16: a wrong code while turning it on keeps the person signed in (a 401 would have ended the session)", async () => {
  accountWorld();
  let ended = 0;
  const { setUnauthorizedHandler } = require("./api"); setUnauthorizedHandler(() => { ended += 1; });
  const { el, root } = await open("/account");
  try {
    const card = () => el.querySelector('[data-testid="two-factor"]');
    await click(button(card(), "Turn on two-factor sign-in"));
    await type(field(el, "mfa-pw"), "good-pass-123"); await click(button(card(), "Continue")); await flush();
    await type(field(el, "mfa-first"), "000000"); await click(button(card(), "Confirm and turn on")); await flush();
    expect(card().textContent).toContain("That code is not valid");
    expect(ended).toBe(0);
  } finally { act(() => root.unmount()); }
});
