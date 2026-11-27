import { clearSession, errorText, loadSession, saveSession } from "./api";

beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); });

test("a normal sign-in lives in sessionStorage only", () => {
  saveSession("tok", 3600, false);
  expect(window.sessionStorage.getItem("aceden_ai_os_session")).toContain("tok");
  expect(window.localStorage.getItem("aceden_ai_os_session")).toBeNull();
  expect(loadSession().remember).toBe(false);
});

test("remember me lives in localStorage and survives a closed tab", () => {
  saveSession("tok", 30 * 86400, true);
  window.sessionStorage.clear();
  const s = loadSession();
  expect(s.token).toBe("tok");
  expect(s.remember).toBe(true);
});

test("an expired session is never returned and is removed", () => {
  saveSession("tok", 60, true, Date.now() - 120000);
  expect(loadSession()).toBeNull();
  expect(window.localStorage.getItem("aceden_ai_os_session")).toBeNull();
});

test("saving replaces any earlier session in the other store", () => {
  saveSession("old", 3600, true);
  saveSession("new", 3600, false);
  expect(window.localStorage.getItem("aceden_ai_os_session")).toBeNull();
  expect(loadSession().token).toBe("new");
});

test("clearSession removes both", () => {
  saveSession("a", 3600, true); clearSession();
  expect(loadSession()).toBeNull();
});

test("a garbage stored value is ignored", () => {
  window.localStorage.setItem("aceden_ai_os_session", "{not json");
  expect(loadSession()).toBeNull();
});

test("error text is readable and never dumps raw JSON", () => {
  expect(errorText(401, { detail: "Invalid credentials" })).toBe("Invalid credentials");
  expect(errorText(422, { detail: [{ msg: "Value error, Password must be 10-128 characters" }] })).toBe("Password must be 10-128 characters");
  expect(errorText(429, {}, "30")).toContain("30 seconds");
  expect(errorText(500, { detail: "boom" })).not.toContain("boom");
});

describe("C12/C16: 403 sentences the person can act on are shown, every other 403 stays the generic role message", () => {
  test("wrong current password and the confirm-your-email hint come through", () => {
    expect(errorText(403, { detail: "Current password is incorrect" })).toBe("Current password is incorrect");
    expect(errorText(403, { detail: "Please confirm your email address first. Open Account and press Send confirmation email." }))
      .toBe("Please confirm your email address first. Open Account and press Send confirmation email.");
  });
  test("any other 403 text is not echoed", () => {
    expect(errorText(403, { detail: "Something internal about roles" })).toMatch(/^Your role does not allow this/);
    expect(errorText(403, { detail: "Current password is incorrect, here is a secret" })).toMatch(/^Your role does not allow this/);
    expect(errorText(403, {})).toMatch(/^Your role does not allow this/);
  });
});
