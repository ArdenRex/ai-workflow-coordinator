import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const TOKEN = "abcdefghijklmnopqrstuvwxyz0123456789_-ABCDE";

function mockFetch(handler) {
  const calls = [];
  global.fetch = jest.fn(async (url, init = {}) => {
    calls.push({ key: `${init.method || "GET"} ${url}`, body: init.body ? JSON.parse(init.body) : null });
    const { status = 200, body = {} } = handler(url, init) || {};
    return { ok: status < 400, status, headers: { get: () => null }, json: async () => body };
  });
  return calls;
}

async function mount(path) {
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<App />); });
  await flush(); await flush();
  return el;
}

async function type(el, id, value) {
  const input = el.querySelector(`#${id}`);
  const setter = Object.getOwnPropertyDescriptor(window.HTMLInputElement.prototype, "value").set;
  await act(async () => { setter.call(input, value); input.dispatchEvent(new Event("input", { bubbles: true })); });
}
const submit = (el) => act(async () => { el.querySelector("form").dispatchEvent(new Event("submit", { bubbles: true, cancelable: true })); });

beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; });

test("sign-in offers Forgot password, and asking shows the same notice without any account hint", async () => {
  const calls = mockFetch(() => ({ status: 202, body: { detail: "x" } }));
  const el = await mount("/");
  expect(calls).toEqual([]);                                             // opening sign-in still makes no call
  const link = [...el.querySelectorAll("a")].find((a) => /forgot/i.test(a.textContent));
  await act(async () => { link.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true })); });
  expect(el.textContent).toContain("Reset your password");
  await type(el, "femail", "  ann@acme.co ");
  await submit(el); await flush();
  expect(calls).toEqual([{ key: "POST /auth/forgot-password", body: { email: "ann@acme.co" } }]);
  expect(el.textContent).toMatch(/If that email has an account/);
});

test("when email is not set up the page says so plainly", async () => {
  mockFetch(() => ({ status: 503, body: { detail: "Password reset by email is not available right now. Please contact support." } }));
  const el = await mount("/");
  const link = [...el.querySelectorAll("a")].find((a) => /forgot/i.test(a.textContent));
  await act(async () => { link.dispatchEvent(new MouseEvent("click", { bubbles: true, cancelable: true })); });
  await type(el, "femail", "ann@acme.co");
  await submit(el); await flush();
  expect(el.textContent).toMatch(/not available right now/);
});

test("the reset page takes the token from the link, removes it from the address bar, and sets the password", async () => {
  saveSession("old-token", 3600, false);
  const calls = mockFetch(() => ({ status: 204, body: null }));
  const el = await mount(`/reset-password#token=${TOKEN}`);
  expect(window.location.hash).toBe("");                                 // not left in the address bar or history
  expect(window.location.href).not.toContain(TOKEN);
  const mine = () => calls.filter((c) => c.key !== "GET /auth/me");     // the app's own session check on load is not the reset page
  expect(mine()).toEqual([]);                                            // opening the page makes no reset call
  await type(el, "npw", "a-brand-new-password-9");
  await type(el, "npw2", "a-brand-new-password-9");
  await submit(el); await flush();
  expect(mine()).toEqual([{ key: "POST /auth/reset-password", body: { token: TOKEN, new_password: "a-brand-new-password-9" } }]);
  expect(el.textContent).toMatch(/password was changed/);
  expect(window.localStorage.getItem("aceden_ai_os_session") || window.sessionStorage.getItem("aceden_ai_os_session")).toBeNull();
});

test("mismatched or short passwords never reach the server", async () => {
  const calls = mockFetch(() => ({ status: 204, body: null }));
  const el = await mount(`/reset-password#token=${TOKEN}`);
  await type(el, "npw", "a-brand-new-password-9");
  await type(el, "npw2", "a-brand-new-password-8");
  await submit(el);
  expect(el.textContent).toMatch(/do not match/);
  await type(el, "npw", "short"); await type(el, "npw2", "short");
  await submit(el);
  expect(el.textContent).toMatch(/at least 10/);
  expect(calls).toEqual([]);
});

test("an expired or used link shows the server's plain message", async () => {
  mockFetch(() => ({ status: 400, body: { detail: "This reset link is invalid or has expired. Request a new one." } }));
  const el = await mount(`/reset-password#token=${TOKEN}`);
  await type(el, "npw", "a-brand-new-password-9"); await type(el, "npw2", "a-brand-new-password-9");
  await submit(el); await flush();
  expect(el.textContent).toMatch(/invalid or has expired/);
});

test("a reset page with no token explains and offers the way back, with no form", async () => {
  const calls = mockFetch(() => ({}));
  const el = await mount("/reset-password");
  expect(el.textContent).toMatch(/not complete/);
  expect(el.querySelector("#npw")).toBeNull();
  expect(calls).toEqual([]);
});
