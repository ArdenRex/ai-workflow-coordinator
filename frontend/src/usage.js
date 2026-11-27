// B3: display helpers for the AI usage page. Pure functions; the API returns counts and fixed codes only (never prompts or answers).
export const MIN_CAP = 1000;
export const MAX_CAP = 10000000000;

export function formatUnits(n) {
  const v = Number(n);
  if (!Number.isFinite(v) || v < 0) return "—";
  if (v < 10000) return v.toLocaleString("en-US");
  if (v < 1000000) return `${Math.round(v / 100) / 10}K`;
  return v < 1000000000 ? `${Math.round(v / 100000) / 10}M` : `${Math.round(v / 100000000) / 10}B`;
}

export function monthLabel(ym) {
  const m = /^(\d{4})-(\d{2})$/.exec(String(ym || ""));
  if (!m || +m[2] < 1 || +m[2] > 12) return "This month";
  return new Date(Date.UTC(+m[1], +m[2] - 1, 1)).toLocaleString("en-US", { month: "long", year: "numeric", timeZone: "UTC" });
}

export const dayText = (iso) => {
  const d = new Date(`${String(iso || "").slice(0, 10)}T00:00:00Z`);
  return Number.isNaN(d.getTime()) ? "" : d.toLocaleString("en-US", { month: "short", day: "numeric", timeZone: "UTC" });
};

// Plain words for the status the server computed. Unknown values are shown as unknown, never guessed.
export function usageState(view) {
  if (!view) return null;
  const who = view.blocked_by === "platform" ? "the plan's monthly allowance" : "the limit your admins set";
  if (view.status === "blocked") return { tone: "bad", label: "Limit reached", detail: `The AI is paused for this workspace because it used up ${who}. It resumes on ${dayText(view.resets_on)} or when an admin raises the limit.` };
  if (view.status === "warning") return { tone: "warn", label: "Close to the limit", detail: `${view.percent}% of the monthly allowance is used. When it is gone the AI pauses until ${dayText(view.resets_on)}.` };
  if (view.status === "ok") return { tone: "ok", label: view.percent === null ? "No limit in force" : "Within the limit", detail: view.percent === null ? "Nothing is capping the AI right now. You can set a limit below." : `${view.percent}% of the monthly allowance is used.` };
  return null;
}

// "50000", "50,000", "50k", "2.5m" -> number. Empty -> null (clears the limit). Anything else, or out of range -> { error }.
export function parseCap(text) {
  const s = String(text == null ? "" : text).trim().toLowerCase().replace(/[,\s_]/g, "");
  if (s === "") return { value: null };
  const m = /^(\d+(?:\.\d+)?)([km]?)$/.exec(s);
  if (!m) return { error: "Type a number such as 50000, 50k or 2m." };
  const value = Math.round(parseFloat(m[1]) * (m[2] === "k" ? 1000 : m[2] === "m" ? 1000000 : 1));
  if (value < MIN_CAP || value > MAX_CAP) return { error: `The limit must be between ${MIN_CAP.toLocaleString("en-US")} and ${MAX_CAP.toLocaleString("en-US")}.` };
  return { value };
}

// Bar widths for the day-by-day list, relative to the busiest day.
export function dayBars(days) {
  const list = Array.isArray(days) ? days : [];
  const top = Math.max(1, ...list.map((d) => d.units || 0));
  return list.map((d) => ({ ...d, width: Math.max(d.units > 0 ? 2 : 0, Math.round(((d.units || 0) / top) * 100)) }));
}
