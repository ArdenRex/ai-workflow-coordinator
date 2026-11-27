import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const ME = { id: "u1", email: "ann@b.co", full_name: "Ann Lee" };

function world({ perms = ["*"], role = "owner", fail = {}, events } = {}) {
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
    if (key.startsWith("GET /workspaces/w1/activity")) return reply(rows);
    if (key.startsWith("GET /workspaces/w1/approvals")) return reply([]);
    if (key.startsWith("GET /workspaces/w1/plans")) return reply([]);
    return reply({ detail: "nope" }, 404);
  });
  return { calls };
}


const click = (el) => act(async () => { el.dispatchEvent(new MouseEvent("click", { bubbles: true })); });
const byText = (el, text) => [...el.querySelectorAll("button")].find((b) => b.textContent.startsWith(text));
async function openAt(path) {
  saveSession("tok", 3600, false);
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<App />); }); await flush(); await flush();
  return { el, root };
}
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; document.documentElement.removeAttribute("data-theme"); });

test("A9: choosing Light on the Account page applies it at once and remembers it", async () => {
  world();
  const { el, root } = await openAt("/account");
  try {
    const group = el.querySelector('[aria-label="Colour theme"]');
    expect([...group.querySelectorAll("button")].map((b) => b.textContent)).toEqual(["Dark", "Light", "Match my device"]);
    expect(byText(group, "Dark").getAttribute("aria-pressed")).toBe("true");
    await click(byText(group, "Light"));
    expect(document.documentElement.getAttribute("data-theme")).toBe("light");
    expect(byText(group, "Light").getAttribute("aria-pressed")).toBe("true");
    expect(window.localStorage.getItem("aceden_ai_os_theme")).toBe("light");
  } finally { act(() => root.unmount()); }
});

test("A9: the phone menu opens and closes, and choosing a page closes it", async () => {
  world();
  const { el, root } = await openAt("/");
  try {
    const nav = el.querySelector("#main-nav"); const toggle = el.querySelector(".menu-btn");
    expect(nav.classList.contains("open")).toBe(false); expect(toggle.getAttribute("aria-expanded")).toBe("false");
    await click(toggle);
    expect(nav.classList.contains("open")).toBe(true); expect(toggle.getAttribute("aria-expanded")).toBe("true"); expect(toggle.textContent).toBe("Close");
    await click([...nav.querySelectorAll("button.nav")].find((b) => b.textContent.startsWith("Account")));
    expect(nav.classList.contains("open")).toBe(false); expect(el.textContent).toContain("Appearance");
  } finally { act(() => root.unmount()); }
});
