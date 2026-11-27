// A5: the "AI rules" screen. Pure helpers: no network, no storage. The server enforces every rule (it refuses unsafe combinations
// and a stale version); the checks here only explain problems before the save and keep the form honest.
export const LEVELS = [
  { level: 1, name: "Observe", text: "The AI only looks. Choice is recorded; for now it behaves like level 3." },
  { level: 2, name: "Recommend", text: "The AI suggests what to do. Choice is recorded; for now it behaves like level 3." },
  { level: 3, name: "Prepare", text: "The AI prepares actions and you approve them. Reading runs on its own. This is the default." },
  { level: 4, name: "Run pre-approved actions", text: "Needs a limit on runs. Only actions you name as pre-approved can run without asking, and only if low-impact. Naming them is not on this screen yet." },
  { level: 5, name: "Autonomous within safeguards", text: "Needs a limit on runs, a failure rule and owner approval of high-risk actions. It adds safeguards, not extra powers: high-risk actions always need approval." },
];
export const WINDOWS = [{ seconds: 60, label: "minute" }, { seconds: 3600, label: "hour" }, { seconds: 86400, label: "day" }];
export const windowLabel = (s) => (WINDOWS.find((w) => w.seconds === s) || { label: "period" }).label;
export const MAX_RUNS = 100000, MAX_FAILS = 1000;
const DEFAULT_CAP = { max: 100, window: 86400 }, DEFAULT_ESC = { threshold: 5, window: 3600 };

export function policyToForm(v) {
  const cap = v.execution_limit, esc = v.escalation, route = v.approval_routing || {};
  return { level: v.autonomy_level, capOn: !!cap, capMax: String(cap ? cap.max_executions : DEFAULT_CAP.max), capWindow: cap ? cap.window_seconds : DEFAULT_CAP.window,
    escOn: !!esc, escThreshold: String(esc ? esc.threshold : DEFAULT_ESC.threshold), escWindow: esc ? esc.window_seconds : DEFAULT_ESC.window,
    routeMedium: route.medium === "owner", routeHigh: route.high === "owner" };
}

// Choosing level 4 or 5 switches on the safeguards it needs (with sensible numbers the person can change).
export function withLevel(form, level) {
  const f = { ...form, level };
  if (level >= 4) f.capOn = true;
  if (level === 5) { f.escOn = true; f.routeHigh = true; }
  return f;
}

const whole = (s, max) => /^\d+$/.test(String(s).trim()) && Number(s) >= 1 && Number(s) <= max;
export function validate(form) {
  const p = [];
  if (form.capOn && !whole(form.capMax, MAX_RUNS)) p.push(`The limit on runs must be a whole number from 1 to ${MAX_RUNS}.`);
  if (form.escOn && !whole(form.escThreshold, MAX_FAILS)) p.push(`The failure count must be a whole number from 1 to ${MAX_FAILS}.`);
  if (form.level >= 4 && !form.capOn) p.push("Levels 4 and 5 need a limit on how many actions the AI may run.");
  if (form.level === 5 && !form.escOn) p.push("Level 5 needs the failure rule switched on.");
  if (form.level === 5 && !form.routeHigh) p.push("Level 5 needs high-risk approvals to go to the owner.");
  return p;
}

// The save replaces the whole policy, so everything this screen does not edit is sent back exactly as loaded.
// The pre-approved list only exists at levels 4 and 5, so it is cleared below level 4 (the server refuses it there).
export function formToBody(form, view) {
  const routing = {}; if (form.routeMedium) routing.medium = "owner"; if (form.routeHigh) routing.high = "owner";
  return { expected_version: view.version, autonomy_level: form.level, disabled_tools: view.disabled_tools || [], approval_required_tools: view.approval_required_tools || [],
    risk_overrides: view.risk_overrides || {}, execution_limit: form.capOn ? { max_executions: Number(form.capMax), window_seconds: form.capWindow } : null,
    escalation: form.escOn ? { threshold: Number(form.escThreshold), window_seconds: form.escWindow } : null, approval_routing: routing,
    auto_execute_tools: form.level >= 4 ? view.auto_execute_tools || [] : [] };
}

export const sameForm = (a, b) => JSON.stringify(a) === JSON.stringify(b);

// Counts of the per-action settings this screen keeps but does not edit.
export function keptSettings(v) {
  const n = (x) => (Array.isArray(x) ? x.length : x && typeof x === "object" ? Object.keys(x).length : 0);
  const out = [];
  if (n(v.disabled_tools)) out.push(`${n(v.disabled_tools)} switched off`);
  if (n(v.approval_required_tools)) out.push(`${n(v.approval_required_tools)} always ask first`);
  if (n(v.risk_overrides)) out.push(`${n(v.risk_overrides)} treated as riskier`);
  if (n(v.auto_execute_tools)) out.push(`${n(v.auto_execute_tools)} pre-approved`);
  return out;
}
