import { act } from "react-dom/test-utils";
import { createRoot } from "react-dom/client";
import App from "./App";
import { saveSession } from "./api";

global.IS_REACT_ACT_ENVIRONMENT = true;
const flush = () => act(async () => { await new Promise((r) => setTimeout(r, 0)); });
const future = (h) => new Date(Date.now() + h * 3600000).toISOString().replace("Z", "");
const TEMPLATES = [{ key: "attention", title: "What needs my attention?", description: "A short list.", goal: "Show me what needs my attention across my connected systems." },
  { key: "changes", title: "What changed this week?", description: "A summary.", goal: "Summarise what changed this week across my connected systems." }];
const SCHED = { id: "s1", workflow_key: "recurring_attention_daily", interval_seconds: 86400, enabled: true, armed_by: "u1", next_fire_at: future(5), last_fired_at: null, fired_count: 0, skipped_count: 0, disabled_reason: null };
const OFF = { ...SCHED, id: "s2", workflow_key: "recurring_changes_weekly", interval_seconds: 604800, enabled: false, disabled_reason: "owner_unavailable" };
const WF = [{ key: "recurring_attention_daily", name: "What needs my attention? (every day)", version: 1, status: "active", steps: 1, triggers: [] }, { key: "recurring_changes_weekly", name: "What changed this week? (every week)", version: 1, status: "active", steps: 1, triggers: [] }];
const RUN = { id: "r1", workflow_key: "recurring_attention_daily", version: 1, status: "running", requested_by: "u1", trigger_type: "schedule", step_count: 1, cancel_requested: false, error_code: null, created_at: "2026-11-18T08:00:00", steps: [] };

function fake(perms, schedules = [SCHED, OFF], status = { state: "running", last_beat_at: new Date(Date.now() - 20000).toISOString(), interval_seconds: 60 }) {
  const ws = { id: "w1", name: "Acme", slug: "acme", role: "admin", created_at: "2026-01-01T00:00:00", permissions: perms };
  const routes = { "GET /auth/me": { id: "u1", email: "a@b.co", full_name: "Ann" }, "GET /workspaces": [ws], "GET /workspaces/w1": ws, "GET /workspaces/w1/approvals?limit=50": [], "GET /workspaces/w1/plans?limit=30": [],
    "GET /workspaces/w1/workflow-schedules": schedules, "GET /workspaces/w1/workflows": WF, "GET /workspaces/w1/workflow-runs?limit=20": [RUN], "GET /workspaces/w1/plans/templates": TEMPLATES, ...(status ? { "GET /workspaces/w1/workflow-scheduler": status } : {}) };
  const sent = [];
  global.fetch = jest.fn(async (url, init = {}) => {
    const m = init.method || "GET";
    if (m !== "GET") { sent.push({ m, url, body: init.body ? JSON.parse(init.body) : null });
      const out = url.endsWith("/workflow-tick") ? { fired: 1, skipped: 0, disabled: 0, driven: 1, states: {}, errors: {} } : { ...SCHED };
      return { ok: true, status: 200, headers: { get: () => null }, json: async () => out }; }
    const body = routes[`${m} ${url}`];
    return { ok: body !== undefined, status: body !== undefined ? 200 : 404, headers: { get: () => null }, json: async () => body ?? { detail: "nope" } };
  });
  return sent;
}
async function mount(path) {
  window.history.pushState({}, "", path);
  const el = document.createElement("div"); document.body.appendChild(el);
  await act(async () => { createRoot(el).render(<App />); });
  await flush(); await flush();
  return el;
}
const click = (el) => act(async () => { el.click(); });
const btn = (el, t) => Array.from(el.querySelectorAll("button")).find((b) => b.textContent === t);
beforeEach(() => { window.localStorage.clear(); window.sessionStorage.clear(); document.body.innerHTML = ""; window.confirm = jest.fn(() => true); });

test("A7: schedules show a plain name, interval, state, the off reason, recent runs and the scheduler note", async () => {
  fake(["agent:run", "agent:manage"]);
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  const cards = el.querySelectorAll('[data-testid="schedule"]');
  expect(cards).toHaveLength(2);
  expect(cards[0].textContent).toContain("What needs my attention? (every day)");
  expect(cards[0].textContent).toContain("Every day");
  expect(cards[1].textContent).toContain("no longer has admin rights");
  expect(el.textContent).toContain("only run when the platform's scheduler runs");
  expect(el.querySelector('[data-testid="run"]').textContent).toContain("Scheduled");
});

test("A7: an admin turns a task on: the workflow is defined first, then armed with the same key and interval", async () => {
  const sent = fake(["agent:run", "agent:manage"], []);
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  await act(async () => { const s = el.querySelector("#r-task"); const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set; set.call(s, "changes"); s.dispatchEvent(new Event("change", { bubbles: true })); });
  await click(btn(el, "Turn on"));
  await flush();
  const [def, arm] = sent;
  expect(def).toMatchObject({ m: "POST", url: "/workspaces/w1/workflows" });
  expect(def.body.id).toBe("recurring_changes_weekly");
  expect(def.body.steps[0].instruction).toContain("Summarise what changed");
  expect(arm).toMatchObject({ m: "POST", url: "/workspaces/w1/workflow-schedules", body: { workflow_key: "recurring_changes_weekly", interval_seconds: 604800 } });
  expect(el.textContent).toContain("Turned on.");
});

test("A7: a task that already exists with that frequency cannot be added twice", async () => {
  const sent = fake(["agent:run", "agent:manage"]);
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  await act(async () => { const s = el.querySelector("#r-freq"); const set = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value").set; set.call(s, "daily"); s.dispatchEvent(new Event("change", { bubbles: true })); });
  expect(el.textContent).toContain("already set up with this frequency");
  expect(btn(el, "Turn on").disabled).toBe(true);
  expect(sent).toHaveLength(0);
});

test("A7: turning off asks first; an off task can be turned on again; run-due shows a summary", async () => {
  const sent = fake(["agent:run", "agent:manage"]);
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  window.confirm = jest.fn(() => false);
  await click(btn(el, "Turn off"));
  expect(sent).toHaveLength(0);
  window.confirm = jest.fn(() => true);
  await click(btn(el, "Turn off")); await flush();
  expect(sent[0]).toMatchObject({ url: "/workspaces/w1/workflow-schedules/disarm", body: { workflow_key: "recurring_attention_daily", interval_seconds: 86400 } });
  await click(btn(el, "Turn on again")); await flush();
  expect(sent[1]).toMatchObject({ url: "/workspaces/w1/workflow-schedules", body: { workflow_key: "recurring_changes_weekly", interval_seconds: 604800 } });
  await click(btn(el, "Run due tasks now")); await flush();
  expect(sent[2].url).toBe("/workspaces/w1/workflow-tick");
  expect(el.textContent).toContain("Checked. 1 started, 1 worked on.");
});

test("A7: a member sees the schedules but has no controls; a role without run rights gets an explanation and no calls", async () => {
  const sent = fake(["agent:run"]);
  saveSession("tok", 3600, false);
  let el = await mount("/recurring");
  expect(el.querySelectorAll('[data-testid="schedule"]')).toHaveLength(2);
  expect(btn(el, "Turn off")).toBeUndefined();
  expect(btn(el, "Turn on")).toBeUndefined();
  expect(btn(el, "Stop")).toBeUndefined();
  expect(sent).toHaveLength(0);
  document.body.innerHTML = "";
  fake([]);
  el = await mount("/recurring");
  expect(el.textContent).toContain("Your role cannot run tasks");
  expect(global.fetch.mock.calls.some((c) => /workflow/.test(c[0]))).toBe(false);
});

test("A7b: the page says whether the scheduler is running, not running, or never set up, and works if the status cannot be read", async () => {
  const text = async (status) => { document.body.innerHTML = ""; saveSession("tok", 3600, false); fake(["*"], undefined, status); const el = await mount("/recurring"); return el; };
  let el = await text(undefined);
  expect(el.querySelector('[data-testid="scheduler-status"]').textContent).toContain("Scheduler running");
  el = await text({ state: "stale", last_beat_at: new Date(Date.now() - 600000).toISOString(), interval_seconds: 60 });
  expect(el.querySelector('[data-testid="scheduler-status"]').textContent).toContain("Scheduler not running"); expect(el.textContent).toContain("last seen 10 min ago");
  el = await text({ state: "never", last_beat_at: null, interval_seconds: null });
  expect(el.querySelector('[data-testid="scheduler-status"]').textContent).toContain("Scheduler not set up");
  el = await text(null);                                                                          // the lookup fails (404): no status line, the rest still works
  expect(el.querySelector('[data-testid="scheduler-status"]')).toBeNull(); expect(el.textContent).toContain("Your recurring tasks");
});

const CAL = { ...SCHED, id: "s3", workflow_key: "recurring_attention_calendar", interval_seconds: 86400, weekdays: [0, 2], time: "09:00", timezone: "Asia/Karachi" };
const setVal = (el, value, proto = HTMLInputElement) => act(async () => {
  Object.getOwnPropertyDescriptor(proto.prototype, "value").set.call(el, value);
  el.dispatchEvent(new Event(proto === HTMLSelectElement ? "change" : "input", { bubbles: true }));
});

test("C8: a calendar schedule reads as days and a time, and turning it back on keeps its days", async () => {
  const sent = fake(["agent:run", "agent:manage"], [{ ...CAL, enabled: false, disabled_reason: null }]);
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  expect(el.querySelector('[data-testid="schedule"]').textContent).toContain("Every Mon, Wed at 09:00 (Asia/Karachi)");
  await click(btn(el, "Turn on again"));
  const arm = sent.find((x) => x.url.endsWith("/workflow-schedules"));
  expect(arm.body).toEqual({ workflow_key: "recurring_attention_calendar", interval_seconds: 86400, weekdays: [0, 2], time: "09:00", timezone: "Asia/Karachi" });
});

test("C8: an admin picks days and a time; the workflow is defined, then armed with those days, that time and a timezone", async () => {
  const sent = fake(["agent:run", "agent:manage"], []);
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  await setVal(el.querySelector("#r-freq"), "calendar", HTMLSelectElement);
  expect(el.textContent).toContain("never catches up on missed days");
  await click(el.querySelector('input[aria-label="Wed"]'));
  await setVal(el.querySelector("#r-time"), "07:30");
  await click(btn(el, "Turn on"));
  expect(sent[0].url).toMatch(/\/workflows$/); expect(sent[0].body.triggers).toEqual([{ type: "manual" }, { type: "schedule", interval_seconds: 86400 }]);
  expect(sent[1].url).toMatch(/\/workflow-schedules$/);
  expect(sent[1].body).toEqual({ workflow_key: "recurring_attention_calendar", interval_seconds: 86400, weekdays: [0, 2], time: "07:30", timezone: expect.any(String) });
  expect(sent[1].body.timezone.length).toBeGreaterThan(1);
});

test("C8: with no day chosen the button is blocked and says why; an interval choice still arms with no calendar fields", async () => {
  const sent = fake(["agent:run", "agent:manage"], []);
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  await setVal(el.querySelector("#r-freq"), "calendar", HTMLSelectElement);
  await click(el.querySelector('input[aria-label="Mon"]'));                      // Monday was the only day: now none
  expect(el.textContent).toContain("Choose at least one day."); expect(btn(el, "Turn on").disabled).toBe(true);
  await setVal(el.querySelector("#r-freq"), "weekly", HTMLSelectElement);
  await click(btn(el, "Turn on"));
  expect(sent[1].body).toEqual({ workflow_key: "recurring_attention_weekly", interval_seconds: 604800 });
});

test("C8: a person who cannot manage sees no calendar form", async () => {
  fake(["agent:run"], [CAL]);
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  expect(el.querySelector("#r-freq")).toBeNull(); expect(el.textContent).toContain("Every Mon, Wed at 09:00");
});

test("C9: What happened? loads the run and shows plain outcome lines; hides again; a failed load says so", async () => {
  fake(["agent:run"]);
  const base = global.fetch;
  global.fetch = jest.fn(async (url, init = {}) => {
    if (url.endsWith("/workflow-runs/r1")) return { ok: true, status: 200, headers: { get: () => null }, json: async () => ({ ...RUN, status: "succeeded", steps: [{ key: "run", status: "succeeded", result: { outcome: "no_action", reason: "LEAK" }, error_code: null }] }) };
    return base(url, init);
  });
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  expect(el.querySelector('[data-testid="run-details"]')).toBeNull();
  await click(btn(el, "What happened?"));
  const d = el.querySelector('[data-testid="run-details"]');
  expect(d.textContent).toContain("The AI looked and found nothing to do."); expect(d.textContent).not.toContain("LEAK");
  expect(global.fetch.mock.calls.some(([u]) => u.endsWith("/workflow-runs/r1"))).toBe(true);
  await click(btn(el, "Hide what happened"));
  expect(el.querySelector('[data-testid="run-details"]')).toBeNull();
});

test("C9: a run that cannot be loaded shows a plain message", async () => {
  fake(["agent:run"]);                                                          // no route for /workflow-runs/r1 -> 404
  saveSession("tok", 3600, false);
  const el = await mount("/recurring");
  await click(btn(el, "What happened?"));
  expect(el.querySelector('[data-testid="run-details"]').textContent).toContain("Could not load this run");
});
