// A7: recurring tasks. Pure helpers: no network, no storage. A recurring task is a one-step workflow built from one of the server's
// ready-made tasks plus a fixed interval; the server owns the wording, runs it as the person who turned it on, and keeps every
// approval, policy and audit rule. C8: besides fixed intervals, a task can run on chosen weekdays at a time of day in a timezone.
export const AGENT_ID = "insight_agent";
export const FREQUENCIES = [
  { key: "daily", label: "Every day", seconds: 86400 },
  { key: "weekly", label: "Every week", seconds: 604800 },
  { key: "biweekly", label: "Every 2 weeks", seconds: 1209600 },
  { key: "monthly", label: "Every 30 days", seconds: 2592000 },
];
export const frequencyOf = (seconds) => FREQUENCIES.find((f) => f.seconds === seconds) || null;
export const intervalText = (seconds) => { const f = frequencyOf(seconds); if (f) return f.label; const d = seconds / 86400; return Number.isInteger(d) ? `Every ${d} days` : `Every ${Math.round(seconds / 60)} minutes`; };

// C8: weekday and time-of-day schedules. The workflow still declares one daily trigger (the anchor); the server fires it only on the chosen days.
export const CALENDAR_FREQ = { key: "calendar", label: "On chosen days", seconds: 86400 };
export const DAYS = [{ n: 0, label: "Mon" }, { n: 1, label: "Tue" }, { n: 2, label: "Wed" }, { n: 3, label: "Thu" }, { n: 4, label: "Fri" }, { n: 5, label: "Sat" }, { n: 6, label: "Sun" }];
export const localZone = () => { try { return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC"; } catch (_) { return "UTC"; } };
export const calendarBody = (days, time, tz) => ({ weekdays: [...new Set(days)].sort((a, b) => a - b), time, timezone: tz });
export function calendarError(days, time) {
  if (!days || days.length === 0) return "Choose at least one day.";
  if (!/^([01]\d|2[0-3]):[0-5]\d$/.test(time || "")) return "Enter a time.";
  return "";
}
export function calendarText(s) {
  const d = [...(s.weekdays || [])].sort((a, b) => a - b);
  const which = d.length === 7 ? "Every day" : d.join() === "0,1,2,3,4" ? "Every weekday" : `Every ${d.map((n) => DAYS[n].label).join(", ")}`;
  return `${which} at ${s.time} (${s.timezone})`;
}
export const scheduleText = (s) => (s.weekdays ? calendarText(s) : intervalText(s.interval_seconds));

export const workflowKey = (templateKey, freqKey) => `recurring_${templateKey}_${freqKey}`;

// The workflow definition for a ready-made task. Sending it again unchanged is a no-op on the server, so turning on a task twice is safe.
export function definitionFor(template, freq) {
  return { id: workflowKey(template.key, freq.key), name: `${template.title} (${freq.label.toLowerCase()})`, description: template.description || "", version: 1,
    steps: [{ id: "run", agent_id: AGENT_ID, instruction: template.goal }], triggers: [{ type: "manual" }, { type: "schedule", interval_seconds: freq.seconds }] };
}

const OFF_REASONS = {
  owner_unavailable: "The person who turned it on no longer has admin rights, so it was switched off.",
  trigger_removed: "The task was changed and no longer repeats, so it was switched off.",
  workflow_unavailable: "The task was retired, so it was switched off.",
  definition_invalid: "The saved task failed a safety check, so it was switched off.",
};
export const offReason = (code) => (code ? OFF_REASONS[code] || "It was switched off." : "You switched it off.");

// One line for a schedule: on and when, due and waiting, or off and why.
export function scheduleState(s, now = Date.now()) {
  const next = Date.parse(/Z|[+-]\d\d:?\d\d$/.test(s.next_fire_at || "") ? s.next_fire_at : `${s.next_fire_at}Z`);
  if (!s.enabled) return { tone: "off", label: "Off", detail: offReason(s.disabled_reason) };
  if (Number.isFinite(next) && next <= now) return { tone: "warn", label: "Due", detail: "It is due now and waits for the scheduler. An admin can press \"Run due tasks now\"." };
  return { tone: "ok", label: "On", detail: "" };
}

export const RUN_LABELS = { pending: "Queued", running: "Running", succeeded: "Done", failed: "Failed", cancelled: "Cancelled" };
export const RUN_TONES = { pending: "warn", running: "warn", succeeded: "ok", failed: "bad", cancelled: "off" };
export const TRIGGER_LABELS = { schedule: "Scheduled", manual: "Started by hand", event: "Started by an event" };
export const isActiveRun = (r) => r.status === "pending" || r.status === "running";

// Names come from the workflow list; unknown keys read as a readable name.
export function taskName(key, workflows) {
  const w = (workflows || []).find((x) => x.key === key);
  return (w && w.name) || String(key || "").replace(/_/g, " ");
}

export function tickSummary(t) {
  if (!t) return "";
  const bits = [];
  if (t.fired) bits.push(`${t.fired} started`);
  if (t.driven) bits.push(`${t.driven} worked on`);
  if (t.skipped) bits.push(`${t.skipped} skipped because the last run was still going`);
  if (t.disabled) bits.push(`${t.disabled} switched off`);
  const errs = Object.values(t.errors || {}).reduce((a, b) => a + b, 0);
  if (errs) bits.push(`${errs} had a problem`);
  return bits.length ? `Checked. ${bits.join(", ")}.` : "Checked. Nothing was due.";
}

// A7b: is the scheduler worker running? `s` is the server's heartbeat answer; anything unexpected (or a failed lookup) says nothing
// rather than guessing, so the page never shows a false "running" or a false alarm.
export function schedulerStatus(s, now = Date.now()) {
  if (!s || typeof s.state !== "string") return null;
  const beat = Date.parse(/Z|[+-]\d\d:?\d\d$/.test(s.last_beat_at || "") ? s.last_beat_at : `${s.last_beat_at}Z`);
  const ago = Number.isFinite(beat) ? `${agoText(Math.max(0, Math.round((now - beat) / 1000)))} ago` : "a while ago";
  if (s.state === "running") return { tone: "ok", label: "Scheduler running", detail: `Last checked ${ago}. Due tasks start by themselves.` };
  if (s.state === "stale") return { tone: "bad", label: "Scheduler not running", detail: `It was last seen ${ago}. Tasks stay "Due" until it is started again. An admin can press "Run due tasks now" meanwhile.` };
  if (s.state === "never") return { tone: "warn", label: "Scheduler not set up", detail: "It has not reported yet. Until it is started, tasks stay \"Due\" and an admin can press \"Run due tasks now\"." };
  return null;
}
const agoText = (sec) => (sec < 90 ? `${sec} s` : sec < 5400 ? `${Math.round(sec / 60)} min` : sec < 129600 ? `${Math.round(sec / 3600)} h` : `${Math.round(sec / 86400)} days`);

// C9: what a run did. Step results hold only fixed words and ids (never the AI's text), so this turns them into plain sentences.
// Anything unexpected reads as a neutral line rather than a guess.
const STEP_FAIL = { run_expired: "It took too long and was stopped.", step_timeout: "It took too long and was stopped.", llm_rate_limited: "The AI service was busy.", llm_timeout: "The AI service did not answer in time.", llm_unavailable: "The AI service was not available.", llm_auth_failed: "The AI provider key was refused. Check AI settings.", run_cancelled: "It was stopped before it finished." };
export function stepOutcome(st) {
  if (!st) return "";
  const r = st.result || {};
  if (st.status === "succeeded") {
    if (r.outcome === "executed") return `The AI carried out an action${typeof r.tool_id === "string" && r.tool_id ? ` (${r.tool_id})` : ""}.`;
    if (r.outcome === "no_action") return "The AI looked and found nothing to do.";
    if (r.outcome === "needs_information") return Number.isInteger(r.missing_count) && r.missing_count > 0 ? `The AI needs ${r.missing_count} more ${r.missing_count === 1 ? "detail" : "details"} from you.` : "The AI needs more information from you.";
    return "Finished.";
  }
  if (st.status === "waiting_approval") return "Waiting for someone to approve an action in Approvals.";
  if (st.status === "failed") return STEP_FAIL[st.error_code] || "It did not finish. Check Approvals and Monitoring.";
  if (st.status === "cancelled") return "It was stopped before it finished.";
  if (st.status === "skipped") return "Skipped because an earlier step did not finish.";
  return st.status === "running" ? "Still working." : "Waiting to start.";
}
export const runDetails = (run) => ((run && run.steps) || []).map((st) => stepOutcome(st)).filter(Boolean);
