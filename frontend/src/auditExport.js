// A8: turns the activity list into a CSV file for compliance. Pure functions, no network.
// The server already limits each row to fixed fields (codes and ids, never content); this file adds no new data.
import { eventLabel } from "./approvals";
import { whoLabel } from "./team";

export const EXPORT_LIMIT = 5000;  // C7: the export endpoint's own maximum rows per download
export const CSV_COLUMNS = ["time_utc", "event", "event_code", "who", "who_id", "action_code", "risk", "agent", "reason", "execution_id", "event_id"];

// One CSV cell. Quotes are doubled and the cell is wrapped when needed. A cell that a spreadsheet could run as a formula
// (starts with = + - @ tab or return) gets a leading apostrophe, so outside text cannot execute when the file is opened.
export function csvCell(value) {
  let s = value === null || value === undefined ? "" : String(value);
  if (/^[=+\-@\t\r]/.test(s)) s = `'${s}`;
  return /[",\r\n]/.test(s) ? `"${s.replace(/"/g, '""')}"` : s;
}

const utc = (s) => {
  if (!s) return "";
  const d = new Date(/Z|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`);
  return Number.isNaN(d.getTime()) ? "" : d.toISOString();
};

export function auditRow(e, members) {
  const d = (e && e.details) || {};
  return [utc(e.created_at), eventLabel(e.event_type), e.event_type, whoLabel(e.actor, members, null), e.actor || "",
    d.tool_id, d.risk, d.agent, d.reason, e.execution_id, e.id].map(csvCell).join(",");
}

// Header plus one line per event, in the order given (newest first). The leading BOM makes Excel read it as UTF-8.
export function buildAuditCsv(events, members) {
  return `\uFEFF${[CSV_COLUMNS.join(","), ...(events || []).map((e) => auditRow(e, members))].join("\r\n")}\r\n`;
}

export const auditFilename = (workspaceName, now = new Date(), range = {}) => {
  const slug = String(workspaceName || "workspace").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-|-$/g, "").slice(0, 40) || "workspace";
  const day = (v) => (/^\d{4}-\d{2}-\d{2}$/.test(v || "") ? v : "");
  const [a, b] = [day(range.start), day(range.end)];
  const when = a || b ? `${a || "start"}_to_${b || "now"}` : now.toISOString().slice(0, 10);
  return `activity-${slug}-${when}.csv`;
};

// C7: the request body for a date range (UTC days, both optional) and the same plain-language checks the server makes.
export const rangeBody = (from, to) => ({ ...(from ? { start: from } : {}), ...(to ? { end: to } : {}) });
export function rangeError(from, to) {
  if (!from || !to) return "";
  const a = Date.parse(`${from}T00:00:00Z`), b = Date.parse(`${to}T00:00:00Z`);
  if (Number.isNaN(a) || Number.isNaN(b)) return "Enter valid dates.";
  if (b < a) return "The end date must not be before the start date.";
  if ((b - a) / 86400000 >= 366) return "Choose a range of at most one year.";
  return "";
}

// Starts the browser download. Kept separate so tests can replace it.
export function downloadCsv(text, filename) {
  const url = URL.createObjectURL(new Blob([text], { type: "text/csv;charset=utf-8" }));
  const a = document.createElement("a");
  a.href = url; a.download = filename; a.style.display = "none";
  document.body.appendChild(a); a.click(); document.body.removeChild(a);
  setTimeout(() => URL.revokeObjectURL(url), 0);
}
