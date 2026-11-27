import { actionTitle } from "./language";
import { planTitle } from "./plans";
// A4: in-app notifications. Built only from data the person can already read (their approval inbox and their own plans),
// so there is no new server data and nothing is sent anywhere. Pure functions: no network, no storage.
export const NOTIFY_POLL_MS = 30000;
export const RECENT_DAYS = 7;       // older decisions and failures are not worth a notification
const MAX_READ = 200;               // cap on remembered "read" ids
const ts = (s) => (s ? Date.parse(/Z|[+-]\d\d:?\d\d$/.test(s) ? s : `${s}Z`) : NaN);

export function buildNotifications({ approvals, plans, meId, now = Date.now() }) {
  const out = [];
  const cutoff = now - RECENT_DAYS * 86400000;
  const list = Array.isArray(approvals) ? approvals : [];
  const waiting = list.filter((a) => a.status === "PENDING" && a.can_decide);
  if (waiting.length) {
    out.push({ id: `waiting:${waiting.map((a) => a.id).sort().join(",")}`, kind: "waiting", tone: "warn", page: "approvals", at: Math.max(...waiting.map((a) => ts(a.created_at) || 0)),
      text: waiting.length === 1 ? "1 approval is waiting for your decision." : `${waiting.length} approvals are waiting for your decision.` });
  }
  for (const a of list) {
    if (!meId || a.requested_by !== meId) continue;
    const approved = a.status === "APPROVED" || a.status === "EXECUTED";
    const word = approved ? "approved" : a.status === "REJECTED" ? "rejected" : a.status === "EXPIRED" ? "expired" : null;
    if (!word) continue;
    const at = ts(a.decided_at) || ts(a.expires_at) || ts(a.created_at);
    if (!(at >= cutoff)) continue;
    out.push({ id: `decided:${a.id}:${word}`, kind: "decided", tone: approved ? "ok" : word === "rejected" ? "bad" : "off", page: approved ? "goals" : "approvals", at,
      text: `Your request "${actionTitle(a.tool_id)}" was ${word}.${approved ? " Open Goals & plans to carry on." : ""}` });
  }
  for (const p of Array.isArray(plans) ? plans : []) {
    if (p.status !== "failed" || (meId && p.requested_by && p.requested_by !== meId)) continue;
    const at = ts(p.finished_at) || ts(p.created_at);
    if (!(at >= cutoff)) continue;
    out.push({ id: `plan:${p.id}:failed`, kind: "failed", tone: "bad", page: "goals", at, text: `"${planTitle(p)}" did not finish. Open Goals & plans to see what went wrong.` });
  }
  return out.sort((x, y) => (y.at || 0) - (x.at || 0));
}

const key = (userId, wsId) => `aceden_ai_os_notif_read:${userId}:${wsId}`;
export function loadRead(userId, wsId) {
  try { const v = JSON.parse(window.localStorage.getItem(key(userId, wsId)) || "[]"); return Array.isArray(v) ? v.filter((x) => typeof x === "string") : []; } catch (_) { return []; }
}
export function saveRead(userId, wsId, ids) {
  try { window.localStorage.setItem(key(userId, wsId), JSON.stringify(ids.slice(-MAX_READ))); } catch (_) { /* storage unavailable: unread state just resets */ }
}
export const unreadOf = (items, read) => items.filter((n) => !read.includes(n.id));
export const waitingCount = (items) => { const w = items.find((n) => n.kind === "waiting"); return w ? Number(w.text.match(/^\d+/)[0]) : 0; };
