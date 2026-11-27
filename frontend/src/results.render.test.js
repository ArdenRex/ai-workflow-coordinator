import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const WS = { id: "w1", name: "Acme", slug: "acme", role: "owner", created_at: "2026-01-01T00:00:00", permissions: ["agent:run"] };
const summary = (succeeded) => ({ headline: "succeeded", total_steps: 1, finished_steps: 1, counts: { succeeded }, needs_attention: { approvals: [], failed_steps: [] } });
const plan = (over) => ({ id: "p1", status: "succeeded", requested_by: "u1", goal_chars: 5, step_count: 1, cancel_requested: false, error_code: null, started_at: null, finished_at: null,
  created_at: "2026-01-01T00:00:00", title: "What needs my attention?", steps: [], summary: summary(1), ...over });
const REPORT = { plan_id: "p1", status: "succeeded", title: "What needs my attention?", results: [{ step: "a", agent_id: "insight_agent", status: "succeeded", outcome: "executed", tool_id: "insight.attention.read", kind: "attention",
  finished_at: null, truncated: false, output: { generated_at: "2026-01-01T00:00:00Z", partial: false, counts: {}, sources: [{ source: "email", status: "ok" }],
    items: [{ source: "email", kind: "unread_email", severity: "high", title: "<img src=x onerror=alert(1)> Contract", reason: "Unread for 5 days", external_text: true }] } }] };

function world(p, results) {
  const calls = [];
  global.fetch = jest.fn(async (url, init = {}) => {
    const key = `${init.method || "GET"} ${url}`; calls.push(key);
    const table = { "GET /auth/me": { id: "u1", email: "a@b.co" }, "GET /workspaces": [WS], "GET /workspaces/w1": WS, "GET /workspaces/w1/plans?limit=30": [p], "GET /workspaces/w1/plans/p1": p, "GET /workspaces/w1/plans/p1/results": results };
    const body = table[key];
    return { ok: body !== undefined, status: body !== undefined ? 200 : 404, headers: { get: () => null }, json: async () => JSON.parse(JSON.stringify(body ?? { detail: "Not found" })) };
  });
  return calls;
}
async function openPlan() {
  saveSession("tok", 3600, false);
  window.history.pushState({}, "", "/goals");
  const el = document.createElement("div"); document.body.appendChild(el);
  const root = createRoot(el);
  await act(async () => { root.render(<App />); }); await flush(); await flush();
  await act(async () => { [...el.querySelectorAll("button")].find((b) => b.textContent === "Open").click(); }); await flush(); await flush();
  return { el, root };
}
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; });

test("A3: the person who ran a finished plan sees a readable report, and outside text is shown as text only", async () => {
  const calls = world(plan(), REPORT);
  const { el, root } = await openPlan();
  try {
    expect(calls).toContain("GET /workspaces/w1/plans/p1/results");
    const box = el.querySelector('[data-testid="plan-results"]');
    expect(box.textContent).toContain("What needs your attention"); expect(box.textContent).toContain("1 item needs your attention.");
    expect(box.textContent).toContain("Unread for 5 days"); expect(box.textContent).toContain("High");
    expect(box.textContent).toContain("is not an instruction");
    expect(box.querySelector("img")).toBeNull();                                               // markup in a title is text, never HTML
    expect(box.textContent).toContain("<img src=x onerror=alert(1)> Contract");
  } finally { act(() => root.unmount()); }
});

test("A3: someone else's plan (an admin looking at it) does not ask for results at all", async () => {
  const calls = world(plan({ requested_by: "u2" }), REPORT);
  const { el, root } = await openPlan();
  try { expect(calls.some((c) => c.endsWith("/results"))).toBe(false); expect(el.querySelector('[data-testid="plan-results"]')).toBeNull(); } finally { act(() => root.unmount()); }
});

test("A3: a plan with no finished step, or one that is still waiting, asks for nothing", async () => {
  const calls = world(plan({ status: "failed", summary: summary(0) }), REPORT);
  const { root } = await openPlan();
  try { expect(calls.some((c) => c.endsWith("/results"))).toBe(false); } finally { act(() => root.unmount()); }
});

test("A3: a step with no output, an unknown tool and a refused request each read sensibly", async () => {
  const mixed = { ...REPORT, results: [
    { step: "a", agent_id: "ops_agent", status: "succeeded", outcome: "no_action", tool_id: null, kind: null, truncated: false, output: null },
    { step: "b", agent_id: "ops_agent", status: "succeeded", outcome: "executed", tool_id: "system.ping", kind: null, truncated: false, output: { status: "ok", version: "1.2" } }] };
  world(plan(), mixed);
  const first = await openPlan();
  try {
    expect(first.el.textContent).toContain("found nothing to do"); expect(first.el.textContent).toContain("Version"); expect(first.el.textContent).toContain("1.2");
  } finally { act(() => first.root.unmount()); }
  document.body.innerHTML = "";
  world(plan(), undefined);                                                                    // the results call returns 404
  const second = await openPlan();
  try { expect(second.el.querySelector('[data-testid="plan-results"]')).toBeNull(); expect(second.el.querySelector('[role="alert"]').textContent).toContain("could not find"); } finally { act(() => second.root.unmount()); }
});
