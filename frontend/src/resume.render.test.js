jest.mock("./plans", () => ({ ...jest.requireActual("./plans"), RESUME_POLL_MS: 20 }));   // fast polling for the test only
import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const sleep = (ms) => act(async () => { await new Promise((r) => setTimeout(r, ms)); });
const WS = { id: "w1", name: "Acme", slug: "acme", role: "owner", created_at: "2026-01-01T00:00:00", permissions: ["agent:run"] };
const STEPS = [{ id: "s1", agent_id: "ops", instruction: "Send the update", depends_on: [] }];
const base = { id: "p1", requested_by: "u1", goal_chars: 20, step_count: 1, cancel_requested: false, error_code: null, started_at: null, finished_at: null, created_at: "2026-01-01T00:00:00", steps: [] };
const WAITING = { ...base, status: "running", summary: { headline: "waiting_approval", total_steps: 1, finished_steps: 0, needs_attention: { approvals: [{ step: "s1", agent: "ops", run_id: "r1", execution_id: "e1" }], failed_steps: [] } } };
const DONE = { ...base, status: "succeeded", summary: { headline: "succeeded", total_steps: 1, finished_steps: 1, needs_attention: { approvals: [], failed_steps: [] } } };

// A tiny fake API whose approval status and plan state can be changed while the page is open.
function world({ approvals }) {
  const state = { runs: [], approvalStatus: "PENDING", planNow: WAITING, approvals };
  global.fetch = jest.fn(async (url, init = {}) => {
    const key = `${init.method || "GET"} ${url}`;
    const reply = (body, ok = true) =>  ({ ok, status: ok ? 200 : 404, headers: { get: () => null }, json: async () => body });
    if (key === "GET /auth/me") return reply({ id: "u1", email: "a@b.co" });
    if (key === "GET /workspaces") return reply([WS]);
    if (key === "GET /workspaces/w1") return reply(WS);
    if (key === "GET /workspaces/w1/plans?limit=30") return reply([state.planNow]);
    if (key === "POST /workspaces/w1/plans") return reply({ decomposition: "planned", message: "Plan ready", plan: { ...base, status: "pending", summary: null }, proposed_steps: STEPS });
    if (key === "POST /workspaces/w1/plans/p1/run") {
      state.runs.push(JSON.parse(init.body));
      if (state.runs.length >= 2) state.planNow = DONE;                       // the second run finds the approval decided
      return reply({ drive_state: state.planNow === DONE ? "completed" : "paused_approval", plan: state.planNow });
    }
    if (key === "GET /workspaces/w1/plans/p1") return reply(state.planNow);
    if (key === "GET /workspaces/w1/approvals?limit=200") return reply(state.approvals(state));
    return reply({ detail: "nope" }, false);
  });
  return state;
}
const type = (el, value) => act(async () => { const set = Object.getOwnPropertyDescriptor(Object.getPrototypeOf(el), "value").set; set.call(el, value); el.dispatchEvent(new Event("input", { bubbles: true })); });
const click = (el) => act(async () => { el.dispatchEvent(new MouseEvent("click", { bubbles: true })); });
const button = (el, text) => [...el.querySelectorAll("button")].find((b) => b.textContent.includes(text));

async function startAndRun() {
  saveSession("tok", 3600, false);
  window.history.pushState({}, "", "/goals");
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<App />); }); await sleep(0);
  await type(el.querySelector("textarea"), "Send the weekly update");
  await click(button(el, "Create plan")); await sleep(0);
  await click(button(el, "Approve and run")); await sleep(0);
  return { el, root };
}

beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; });

test("A1: once the approval is decided the paused plan carries on by itself with the reviewed goal and steps", async () => {
  const w = world({ approvals: (s) => [{ id: "a1", execution_id: "e1", status: s.approvalStatus }] });
  const { el, root } = await startAndRun();
  try {
    expect(w.runs).toHaveLength(1);
    expect(el.querySelector('[data-testid="resume-note"]').textContent).toContain("carries on by itself");
    await sleep(120);
    expect(w.runs).toHaveLength(1);                                           // still pending: nothing is run again
    w.approvalStatus = "APPROVED";
    await sleep(150);
    expect(w.runs).toHaveLength(2);
    expect(w.runs[1]).toEqual({ goal: "Send the weekly update", steps: STEPS });
    expect(el.textContent).toContain("1 of 1 steps finished");
    expect(el.querySelector('[data-testid="resume-note"]')).toBeNull();
    const after = w.runs.length; await sleep(120);
    expect(w.runs).toHaveLength(after);                                       // it stops once the plan is over
  } finally { act(() => root.unmount()); }
});

test("A1: a rejected approval also lets the plan continue, so the server can settle it", async () => {
  const w = world({ approvals: (s) => [{ id: "a1", execution_id: "e1", status: s.approvalStatus }] });
  const { root } = await startAndRun();
  try { w.approvalStatus = "REJECTED"; await sleep(150); expect(w.runs).toHaveLength(2); } finally { act(() => root.unmount()); }
});

test("A1: if the approval cannot be matched the page does not guess; Continue now still works", async () => {
  const w = world({ approvals: () => [] });
  const { el, root } = await startAndRun();
  try {
    await sleep(150);
    expect(w.runs).toHaveLength(1);
    await click(button(el, "Continue now")); await sleep(0);
    expect(w.runs).toHaveLength(2);
    expect(el.textContent).toContain("1 of 1 steps finished");
  } finally { act(() => root.unmount()); }
});

test("A1: a failed approval check is retried and never runs the plan by mistake", async () => {
  let n = 0;
  const w = world({ approvals: () => { n += 1; if (n < 3) throw new Error("boom"); return [{ id: "a1", execution_id: "e1", status: "PENDING" }]; } });
  const { root } = await startAndRun();
  try { await sleep(200); expect(n).toBeGreaterThan(2); expect(w.runs).toHaveLength(1); } finally { act(() => root.unmount()); }
});

test("A1: a waiting plan opened from history says it can only continue from the page where it started", async () => {
  const w = world({ approvals: () => [] });
  w.planNow = WAITING;
  saveSession("tok", 3600, false);
  window.history.pushState({}, "", "/goals");
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  try {
    await act(async () => { root.render(<App />); }); await sleep(0);
    await click(button(el, "Open")); await sleep(0);
    expect(el.querySelector('[data-testid="resume-note"]').textContent).toContain("only carry on from the page where it was started");
    expect(button(el, "Continue now")).toBeUndefined();
    expect(button(el, "Cancel plan")).toBeDefined();
    await sleep(120);
    expect(w.runs).toHaveLength(0);                                           // no goal text, so nothing can be run
  } finally { act(() => root.unmount()); }
});
