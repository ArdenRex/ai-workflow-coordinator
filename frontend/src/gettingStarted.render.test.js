import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import GettingStarted from "./components/GettingStarted";
import { api } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
let mockPerms = [];
jest.mock("./auth/WorkspaceContext", () => ({ useWorkspace: () => ({ current: { id: "w1" }, can: (p) => mockPerms.includes(p) }) }));
jest.mock("./api", () => ({ api: { onboarding: jest.fn() } }));

const ADMIN = ["connection:write", "agent:run", "policy:read", "member:manage"];
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
let box, root;
beforeEach(() => { window.localStorage.clear(); api.onboarding.mockReset(); box = document.createElement("div"); document.body.appendChild(box); root = createRoot(box); });
afterEach(() => { act(() => root.unmount()); box.remove(); });
const show = async (nav = () => {}) => { await act(async () => { root.render(<GettingStarted onNavigate={nav} />); }); await flush(); };
const btn = (t) => [...box.querySelectorAll("button")].find((b) => b.textContent === t);

test("an admin sees five steps, and only the next open one carries a button that goes to the right page", async () => {
  mockPerms = ADMIN;
  api.onboarding.mockResolvedValue({ has_system: true, has_rule: false, has_goal: false, has_teammate: false });
  const nav = jest.fn();
  await show(nav);
  expect(box.textContent).toContain("2 of 5 steps done");
  expect(btn("Invite someone")).toBeUndefined();
  act(() => { btn("Review AI rules").click(); });
  expect(nav).toHaveBeenCalledWith("policy");
});

test("the card is gone when everything is done", async () => {
  mockPerms = ADMIN;
  api.onboarding.mockResolvedValue({ has_system: true, has_rule: true, has_goal: true, has_teammate: true });
  await show();
  expect(box.textContent).toBe("");
});

test("an unknown answer never nags, and Hide is remembered for this workspace only", async () => {
  mockPerms = ["agent:run"];
  api.onboarding.mockResolvedValue({ has_system: null, has_rule: null, has_goal: false, has_teammate: null });
  await show();
  expect(box.textContent).toContain("Ask the AI for something");
  expect(box.textContent).not.toContain("Set how much the AI may do");
  act(() => { btn("Hide this").click(); });
  expect(window.localStorage.getItem("aceden_ai_os_gs_hidden_w1")).toBe("1");
  expect(box.textContent).toBe("");
});

test("a failed lookup hides the card instead of breaking Home", async () => {
  mockPerms = ADMIN;
  api.onboarding.mockRejectedValue(new Error("down"));
  await show();
  expect(box.textContent).toBe("");
});
