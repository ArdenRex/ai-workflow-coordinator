import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
async function openAt(path) {
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<App />); }); await flush(); await flush();
  return { el, root };
}
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; global.fetch = jest.fn(async () => { throw new Error("no network expected"); }); });

test("B1: the Privacy Policy and the Terms open without signing in and make no network call", async () => {
  for (const [path, title] of [["/privacy", "Privacy Policy"], ["/terms", "Terms of Service"]]) {
    const { el, root } = await openAt(path);
    try {
      expect(el.querySelector("h1").textContent).toBe(title);
      expect(el.querySelectorAll("section").length).toBeGreaterThan(8);
      expect(el.querySelector('nav[aria-label="Legal"] [aria-current="page"]').textContent).toBe(title);
      expect(el.querySelector('nav a[href="/"]')).not.toBeNull();
      expect(document.title).toContain(title);
    } finally { act(() => root.unmount()); }
  }
  expect(global.fetch).not.toHaveBeenCalled();
});

test("B1: the sign-in page links to both documents, and Register adds the agreement line", async () => {
  const { el, root } = await openAt("/");
  try {
    expect(el.querySelector('.legal-links a[href="/terms"]')).not.toBeNull(); expect(el.querySelector('.legal-links a[href="/privacy"]')).not.toBeNull();
    expect(el.querySelector('[data-testid="consent"]')).toBeNull();
    await act(async () => { [...el.querySelectorAll('[role="tab"]')].find((b) => b.textContent === "Register").dispatchEvent(new MouseEvent("click", { bubbles: true })); });
    const consent = el.querySelector('[data-testid="consent"]');
    expect(consent.textContent).toContain("Terms of Service"); expect(consent.textContent).toContain("Privacy Policy");
    expect([...consent.querySelectorAll("a")].every((a) => a.target === "_blank" && a.rel.includes("noopener"))).toBe(true);   // opens aside, so the form is kept
  } finally { act(() => root.unmount()); }
});

test("B1: a signed-in person can also read the policy page, and the signed-in app links to it", async () => {
  saveSession("tok", 3600, false);
  const ws = { id: "w1", name: "Acme", slug: "acme", role: "owner", created_at: "2026-01-01T00:00:00", permissions: ["*"] };
  global.fetch = jest.fn(async (url, init = {}) => {
    const key = `${init.method || "GET"} ${url}`;
    const data = key === "GET /auth/me" ? { id: "u1", email: "a@b.co", full_name: "Ann" } : key === "GET /workspaces" ? [ws] : key === "GET /workspaces/w1" ? ws : [];
    return { ok: true, status: 200, headers: { get: () => null }, json: async () => data };
  });
  let r = await openAt("/");
  try { expect(r.el.querySelector('.side .legal-links a[href="/privacy"]')).not.toBeNull(); } finally { act(() => r.root.unmount()); }
  document.body.innerHTML = "";
  r = await openAt("/privacy");
  try { expect(r.el.querySelector("h1").textContent).toBe("Privacy Policy"); expect(r.el.querySelector(".side")).toBeNull(); } finally { act(() => r.root.unmount()); }
});
