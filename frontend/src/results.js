import { actionTitle, fieldLabel } from "./language";
// Turns the stored output of a finished step into something a person can read. Pure: no network, no React.
// The text inside an output can come from outside systems (an email subject, a lead name). It is only ever shown as text.
const SOURCE_LABELS = { calendar: "Calendar", project: "Projects", crm: "CRM", email: "Email" };
const STATE_TEXT = { not_permitted: "your role cannot see this", unavailable: "not connected", auth_failed: "needs to be reconnected", rate_limited: "busy, try again later", failed: "could not be read" };
const SEVERITY = { high: ["High", "bad"], medium: ["Medium", "warn"], low: ["Low", "off"] };
const TIERS = { opportunity: "Opportunity", sales_qualified: "Sales qualified", marketing_qualified: "Marketing qualified" };
export const OUTCOME_TEXT = {
  no_action: "The AI found nothing to do for this step.",
  needs_information: "The AI needed more information to do this step.",
  executed: "Done. This step did not produce anything to show.",
};

export const sourceLabel = (s) => SOURCE_LABELS[s] || fieldLabel(s);
export function formatWhen(s) {
  if (!s) return "";
  const d = new Date(s);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString();
}
const formatDay = (s) => { const d = new Date(s); return Number.isNaN(d.getTime()) ? "" : d.toLocaleDateString(); };
const plural = (n, one, many) => `${n} ${n === 1 ? one : many}`;
const arr = (v) => (Array.isArray(v) ? v : []);
const str = (v) => (typeof v === "string" ? v : "");

// What could not be read, in words. `partial` outputs say so.
function sourceNotes(output) {
  const notes = arr(output.sources).filter((s) => s && s.status && s.status !== "ok").map((s) => `${sourceLabel(s.source)}: ${STATE_TEXT[s.status] || "could not be read"}.`);
  if (output.partial && notes.length === 0) notes.push("Some information could not be read, so this may be incomplete.");
  return notes;
}

// A readable report for one of the four ready-made tasks: { title, summary, items: [{key,tag,tone,title,lines,external}], notes }.
export function reportOf(kind, output) {
  if (!output || typeof output !== "object") return null;
  if (kind === "attention") {
    const items = arr(output.items);
    return { title: "What needs your attention", notes: sourceNotes(output),
      summary: items.length === 0 ? "Nothing needs your attention right now." : `${plural(items.length, "item needs", "items need")} your attention.`,
      items: items.map((i, n) => ({ key: `${n}`, tag: (SEVERITY[i.severity] || [fieldLabel(i.severity)])[0], tone: (SEVERITY[i.severity] || [])[1] || "off", title: str(i.title),
        lines: [str(i.reason), [sourceLabel(i.source), formatWhen(i.when)].filter(Boolean).join(" · ")].filter(Boolean), external: !!i.external_text })) };
  }
  if (kind === "changes") {
    const items = arr(output.items); const from = formatDay(output.window_start), to = formatDay(output.window_end);
    return { title: "What changed", notes: sourceNotes(output),
      summary: items.length === 0 ? `No changes found${from ? ` from ${from} to ${to}` : ""}.` : `${plural(items.length, "change", "changes")}${from ? ` from ${from} to ${to}` : ""}.`,
      items: items.map((i, n) => ({ key: `${n}`, tag: sourceLabel(i.source), tone: "off", title: str(i.title), lines: [str(i.reason), formatWhen(i.when)].filter(Boolean), external: !!i.external_text })) };
  }
  if (kind === "opportunities") {
    const items = arr(output.items); const notes = [];
    if (output.status && output.status !== "ok") notes.push(`CRM: ${STATE_TEXT[output.status] || "could not be read"}.`);
    if (output.truncated) notes.push("Only the top results are shown.");
    return { title: "Qualified leads", notes,
      summary: items.length === 0 ? "No qualified leads found." : `${plural(typeof output.qualified_total === "number" ? output.qualified_total : items.length, "qualified lead", "qualified leads")}.`,
      items: items.map((i, n) => ({ key: `${n}`, tag: TIERS[i.tier] || fieldLabel(i.tier), tone: "ok", title: `${i.rank ? `${i.rank}. ` : ""}${str(i.name)}${i.company ? ` · ${i.company}` : ""}`,
        lines: [str(i.reason), i.fresh ? "Recent activity" : "No recent activity"].filter(Boolean), external: !!i.external_text })) };
  }
  if (kind === "meetings") {
    const meetings = arr(output.meetings); const day = formatDay(output.day || output.window_start);
    return { title: "Meetings", notes: sourceNotes(output),
      summary: meetings.length === 0 ? `No meetings${day ? ` on ${day}` : ""}.` : `${plural(meetings.length, "meeting", "meetings")}${day ? ` on ${day}` : ""}.`,
      items: meetings.map((m, n) => ({ key: `${n}`, tag: m.all_day ? "All day" : [formatWhen(m.start)].filter(Boolean).join(""), tone: arr(m.conflicts_with).length ? "warn" : "off", title: str(m.title),
        lines: [m.location ? `Where: ${m.location}` : "", typeof m.attendee_count === "number" ? plural(m.attendee_count, "attendee", "attendees") : "",
          arr(m.conflicts_with).length ? `Overlaps with another meeting (${arr(m.conflicts_with).length}).` : "",
          ...arr(m.related_leads).map((l) => `Related lead: ${str(l.name)}${l.company ? ` · ${l.company}` : ""}${l.reason ? ` — ${l.reason}` : ""}`)].filter(Boolean), external: !!m.title })) };
  }
  return null;
}

// Plain "label: value" lines for any other tool's output. Nested values are shortened, never expanded without limit.
export function genericLines(output) {
  if (!output || typeof output !== "object") return [];
  return Object.keys(output).slice(0, 40).map((k) => {
    const v = output[k];
    const text = typeof v === "string" ? v : JSON.stringify(v);
    return { key: k, label: fieldLabel(k), value: text.length > 400 ? `${text.slice(0, 400)}…` : text };
  });
}

// One step's heading and what to show when there is no output.
export const stepHeading = (r) => (r.tool_id ? actionTitle(r.tool_id) : `Step ${r.step}`);
export function noOutputText(r) {
  if (r.truncated) return "The result is too large to show here.";
  if (r.status === "succeeded") return OUTCOME_TEXT[r.outcome] || OUTCOME_TEXT.executed;
  if (r.status === "failed") return "This step did not finish.";
  if (r.status === "skipped") return "This step was skipped because an earlier step did not finish.";
  if (r.status === "cancelled") return "This step was cancelled.";
  return "This step has not finished yet.";
}
export const hasAnyOutput = (results) => Array.isArray(results) && results.some((r) => r.output);
