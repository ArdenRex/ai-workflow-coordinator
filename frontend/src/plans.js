// Display helpers for plans. The API never returns goal or instruction text for stored plans, only counts and states.
export const PLAN_LABELS = { pending: "Queued", running: "Running", waiting_approval: "Waiting for approval", succeeded: "Done", failed: "Failed", cancelled: "Cancelled" };
export const STEP_LABELS = { pending: "Queued", running: "Running", waiting_approval: "Waiting for approval", succeeded: "Done", failed: "Failed", skipped: "Skipped", cancelled: "Cancelled" };
export const TONES = { succeeded: "ok", running: "warn", pending: "warn", waiting_approval: "warn", failed: "bad", cancelled: "off", skipped: "off" };

export const headlineOf = (plan) => (plan.summary && plan.summary.headline) || plan.status;
export const isActive = (plan) => ["pending", "running"].includes(plan.status);
export const isFinished = (plan) => ["succeeded", "failed", "cancelled"].includes(plan.status);

// Unique key so that a double click or a retry of the same goal does not create two plans.
export const newKey = () => (window.crypto && window.crypto.randomUUID ? window.crypto.randomUUID() : `k-${Date.now()}-${Math.random().toString(36).slice(2)}`);

export const DECOMPOSITION_TEXT = {
  needs_information: "The AI needs a bit more information before it can plan this.",
  no_action: "The AI did not find anything to do for this goal.",
  rejected: "The AI could not turn this goal into a safe plan.",
};

export function hintForError(err) {
  return err && err.status === 502 ? "The AI is not available right now. Please try again later or contact your workspace administrator." : "";
}

export const stepOrder = (steps) => [...steps].sort((a, b) => a.key.localeCompare(b.key, undefined, { numeric: true }));

// Plan history label: a ready-made task shows its fixed title; custom goals are never stored, so they get a neutral label.
export const planTitle = (plan) => (plan && plan.title) || "Your own goal";

// ---- A1: approve-and-run in one step -------------------------------------------------------------------------------
// Only the person who started a plan can continue it, and plan text is never stored on the server. So the Goals page
// keeps the reviewed goal and steps in memory and, while it stays open, continues the plan by itself once the
// approval it is waiting for has been decided. Nothing here can approve anything.
export const RESUME_POLL_MS = 5000;
export const MAX_AUTO_RESUMES = 6;      // automatic continues per waiting plan; the manual button is never limited

export const isWaitingApproval = (plan) => !!plan && plan.status === "running" && headlineOf(plan) === "waiting_approval";

export function waitingExecutionIds(plan) {
  const list = (plan && plan.summary && plan.summary.needs_attention && plan.summary.needs_attention.approvals) || [];
  return list.map((a) => a && a.execution_id).filter(Boolean);
}

// "decided": every approval the plan waits for has left PENDING (approved, rejected or expired), so continuing is useful.
// "waiting": at least one is still pending.  "unknown": a waiting step has no known approval in the list, so do not guess.
export function approvalVerdict(plan, approvals) {
  const list = (plan && plan.summary && plan.summary.needs_attention && plan.summary.needs_attention.approvals) || [];
  if (list.length === 0) return "unknown";
  const byExecution = new Map((approvals || []).map((a) => [a.execution_id, a.status]));
  let verdict = "decided";
  for (const w of list) {
    const status = w && w.execution_id ? byExecution.get(w.execution_id) : undefined;
    if (status === undefined) return "unknown";
    if (status === "PENDING") verdict = "waiting";
  }
  return verdict;
}
