import { BILLING_ERRORS } from "./billing";
// Thin client for the ACEDEN AI OS API. One place for the base URL, the token and error text.
// Storage: a "remember me" sign-in lives in localStorage until the token's own expiry; otherwise sessionStorage (cleared when the tab closes).
const BASE = (process.env.REACT_APP_API_URL || "").replace(/\/$/, "");
const KEY = "aceden_ai_os_session";

export function loadSession(now = Date.now()) {
  for (const store of [window.localStorage, window.sessionStorage]) {
    try {
      const s = JSON.parse(store.getItem(KEY) || "null");
      if (s && typeof s.token === "string" && typeof s.expiresAt === "number") {
        if (s.expiresAt > now) return { token: s.token, expiresAt: s.expiresAt, remember: store === window.localStorage };
        store.removeItem(KEY); // expired: never offer a token the server will refuse
      }
    } catch (_) { /* unreadable entry: ignore */ }
  }
  return null;
}

export function saveSession(token, expiresInSeconds, remember, now = Date.now()) {
  clearSession();
  const store = remember ? window.localStorage : window.sessionStorage;
  store.setItem(KEY, JSON.stringify({ token, expiresAt: now + expiresInSeconds * 1000 }));
}

export function clearSession() {
  try { window.localStorage.removeItem(KEY); } catch (_) {}
  try { window.sessionStorage.removeItem(KEY); } catch (_) {}
}

// Fixed-text errors from the rules (policy) API; the server never echoes the input.
const POLICY_ERRORS = {
  version_conflict: "Someone else changed these rules while you were editing. The latest rules are shown now. Please check them and save again.",
  invalid_policy: "These settings are not allowed together. Levels 4 and 5 need a limit on runs, and level 5 also needs a failure rule and owner approval of high-risk actions.",
  autonomy_level_unavailable: "That autonomy level is not available.",
};

// Turns the API's error bodies (string, validation list, throttle) into one readable sentence.
export function errorText(status, body, retryAfter) {
  const d = body && body.detail;
  if (d && typeof d === "object" && !Array.isArray(d) && typeof d.code === "string") return POLICY_ERRORS[d.code] || BILLING_ERRORS[d.code] || "That did not work. Please try again.";
  if (status === 429) return `Too many attempts. Please wait ${retryAfter ? `${retryAfter} seconds` : "a moment"} and try again.`;
  if (status === 413) return "That is too large. Try making it shorter and send it again.";
  if (status === 502 || status === 503) return typeof d === "string" ? d : "The AI is not available right now. Please try again in a few minutes.";
  if (status >= 500) return "Something went wrong on our side. Please try again in a moment. If it keeps happening, contact support.";
  if (status === 403 && typeof d === "string" && /^(Current password is incorrect$|Please confirm your email address first)/.test(d)) return d;   // fixed sentences the person can act on
  if (status === 403) return "Your role does not allow this. Ask an admin of your company if you need access.";
  if (status === 404 && (typeof d !== "string" || /^not found$/i.test(d))) return "We could not find that. It may have been removed. Refresh the page and try again.";
  if (status === 401 && typeof d === "string" && /not authenticated|could not validate|expired|invalid token/i.test(d)) return "Your session has ended. Please sign in again.";
  if (typeof d === "string" && /^The memory request is not valid/.test(d)) return "That could not be saved. Check that the title and text are filled in, and that the text does not look like a password or key.";
  if (typeof d === "string" && /^The memory request could not be completed/.test(d)) return "That could not be saved. The knowledge limit may be reached. Remove something old and try again.";
  if (typeof d === "string" && /^The workflow is not valid/.test(d)) return "That task could not be set up. Please try again, and contact support if it keeps happening.";
  if (typeof d === "string" && /^A workflow limit has been reached/.test(d)) return "You have reached the limit for recurring tasks. Turn one off or ask support to raise the limit.";
  if (typeof d === "string" && /^The workflow is not in a state/.test(d)) return "That is already in progress or already done. Refresh the page to see the latest.";
  if (typeof d === "string") return d;
  if (Array.isArray(d) && d.length) {
    return d.map((e) => (e && e.msg ? String(e.msg).replace(/^Value error, /, "") : "Please check what you entered.")).join(" ");
  }
  return "That did not work. Please try again.";
}

export class ApiError extends Error {
  constructor(status, message) { super(message); this.status = status; }
}

let onUnauthorized = () => {};
export function setUnauthorizedHandler(fn) { onUnauthorized = fn; }

export async function request(path, { method = "GET", body, auth = true } = {}) {
  const headers = { "Content-Type": "application/json" };
  if (auth) {
    const session = loadSession();
    if (!session) { onUnauthorized(); throw new ApiError(401, "Please sign in."); }
    headers.Authorization = `Bearer ${session.token}`;
  }
  let res;
  try {
    res = await fetch(`${BASE}${path}`, { method, headers, body: body === undefined ? undefined : JSON.stringify(body) });
  } catch (_) {
    throw new ApiError(0, "Cannot reach the server. Check your connection.");
  }
  if (res.status === 204) return null;
  let data = null;
  try { data = await res.json(); } catch (_) { /* empty or non-JSON body */ }
  if (!res.ok) {
    if (res.status === 401 && auth) onUnauthorized();
    throw new ApiError(res.status, errorText(res.status, data, res.headers.get("Retry-After")));
  }
  return data;
}

export const api = {
  register: (email, password, fullName) =>
    request("/auth/register", { method: "POST", auth: false, body: { email, password, full_name: fullName || null } }),
  login: (email, password, rememberMe) =>
    request("/auth/login", { method: "POST", auth: false, body: { email, password, remember_me: !!rememberMe } }),
  forgotPassword: (email) => request("/auth/forgot-password", { method: "POST", auth: false, body: { email } }),
  verifyEmail: (token) => request("/auth/verify-email", { method: "POST", auth: false, body: { token } }),
  loginMfa: (mfaToken, code) => request("/auth/login/mfa", { method: "POST", auth: false, body: { mfa_token: mfaToken, code } }),
  mfaStatus: () => request("/auth/mfa"),
  mfaSetup: (password) => request("/auth/mfa/setup", { method: "POST", body: { password } }),
  mfaEnable: (code) => request("/auth/mfa/enable", { method: "POST", body: { code } }),
  mfaDisable: (password, code) => request("/auth/mfa/disable", { method: "POST", body: { password, code } }),
  mfaBackupCodes: (password, code) => request("/auth/mfa/backup-codes", { method: "POST", body: { password, code } }),
  emailPreferences: () => request("/auth/email-preferences"),
  setEmailPreferences: (body) => request("/auth/email-preferences", { method: "PUT", body }),
  requestEmailVerification: () => request("/auth/verify-email/request", { method: "POST" }),
  previewInvite: (token) => request("/invites/preview", { method: "POST", body: { token } }),
  acceptInvite: (token) => request("/invites/accept", { method: "POST", body: { token } }),
  invites: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/invites`),
  createInvite: (ws, email, role) => request(`/workspaces/${encodeURIComponent(ws)}/invites`, { method: "POST", body: { email, role } }),
  revokeInvite: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/invites/${encodeURIComponent(id)}`, { method: "DELETE" }),
  resetPassword: (token, newPassword) => request("/auth/reset-password", { method: "POST", auth: false, body: { token, new_password: newPassword } }),
  logout: () => request("/auth/logout", { method: "POST" }),
  me: () => request("/auth/me"),
  changePassword: (current, next, rememberMe) =>
    request("/auth/password", { method: "POST", body: { current_password: current, new_password: next, remember_me: !!rememberMe } }),
  activity: (limit = 50) => request(`/auth/activity?limit=${limit}`),
  exportMyData: () => request("/auth/me/export"),
  deleteMyAccount: (password) => request("/auth/me", { method: "DELETE", body: { password } }),
  exportWorkspace: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/export`),
  deleteWorkspace: (ws, password, confirmName) => request(`/workspaces/${encodeURIComponent(ws)}`, { method: "DELETE", body: { password, confirm_name: confirmName } }),
  workspaces: () => request("/workspaces"),
  createWorkspace: (name) => request("/workspaces", { method: "POST", body: { name } }),
  workspace: (id) => request(`/workspaces/${encodeURIComponent(id)}`),
  onboarding: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/onboarding`),
  members: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/members`),
  addMember: (ws, email, role) => request(`/workspaces/${encodeURIComponent(ws)}/members`, { method: "POST", body: { email, role } }),
  changeRole: (ws, userId, role) => request(`/workspaces/${encodeURIComponent(ws)}/members/${encodeURIComponent(userId)}`, { method: "PATCH", body: { role } }),
  removeMember: (ws, userId) => request(`/workspaces/${encodeURIComponent(ws)}/members/${encodeURIComponent(userId)}`, { method: "DELETE" }),
  credentials: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/credentials`),
  createCredential: (ws, body) => request(`/workspaces/${encodeURIComponent(ws)}/credentials`, { method: "POST", body }),
  rotateCredential: (ws, id, secret) => request(`/workspaces/${encodeURIComponent(ws)}/credentials/${encodeURIComponent(id)}/rotate`, { method: "POST", body: { secret } }),
  revokeCredential: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/credentials/${encodeURIComponent(id)}`, { method: "DELETE" }),
  plans: (ws, limit = 30) => request(`/workspaces/${encodeURIComponent(ws)}/plans?limit=${limit}`),
  plan: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/plans/${encodeURIComponent(id)}`),
  createPlan: (ws, goal, idempotencyKey, template) => request(`/workspaces/${encodeURIComponent(ws)}/plans`, { method: "POST", body: { goal, idempotency_key: idempotencyKey, execute: false, ...(template ? { template } : {}) } }),
  planTemplates: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/plans/templates`),
  runPlan: (ws, id, goal, steps) => request(`/workspaces/${encodeURIComponent(ws)}/plans/${encodeURIComponent(id)}/run`, { method: "POST", body: { goal, steps: steps.map((s) => ({ id: s.id, agent_id: s.agent_id, instruction: s.instruction, depends_on: s.depends_on })) } }),
  planResults: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/plans/${encodeURIComponent(id)}/results`),
  cancelPlan: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/plans/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  testCredential: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/credentials/${encodeURIComponent(id)}/test`, { method: "POST" }),
  approvals: (ws, limit = 50) => request(`/workspaces/${encodeURIComponent(ws)}/approvals?limit=${limit}`),
  approve: (ws, id, reason) => request(`/workspaces/${encodeURIComponent(ws)}/approvals/${encodeURIComponent(id)}/approve`, { method: "POST", body: { reason } }),
  reject: (ws, id, reason) => request(`/workspaces/${encodeURIComponent(ws)}/approvals/${encodeURIComponent(id)}/reject`, { method: "POST", body: { reason } }),
  exportActivity: (ws, range) => request(`/workspaces/${encodeURIComponent(ws)}/activity/export`, { method: "POST", body: range }),
  activity_workspace: (ws, limit = 50) => request(`/workspaces/${encodeURIComponent(ws)}/activity?limit=${limit}`),
  oauthProviders: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/oauth/providers`),
  oauthStart: (ws, body) => request(`/workspaces/${encodeURIComponent(ws)}/oauth/start`, { method: "POST", body }),
  policy: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/policy`),
  setPolicy: (ws, body) => request(`/workspaces/${encodeURIComponent(ws)}/policy`, { method: "PUT", body }),
  memoryList: (ws, kind) => request(`/workspaces/${encodeURIComponent(ws)}/memory?limit=200${kind ? `&kind=${encodeURIComponent(kind)}` : ""}`),
  memoryCreate: (ws, body) => request(`/workspaces/${encodeURIComponent(ws)}/memory`, { method: "POST", body }),
  memoryDelete: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/memory/${encodeURIComponent(id)}`, { method: "DELETE" }),
  memorySearch: (ws, query) => request(`/workspaces/${encodeURIComponent(ws)}/memory/search`, { method: "POST", body: { query, limit: 5 } }),
  documents: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/memory/documents`),
  putDocument: (ws, id, body) => request(`/workspaces/${encodeURIComponent(ws)}/memory/documents/${encodeURIComponent(id)}`, { method: "PUT", body }),
  deleteDocument: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/memory/documents/${encodeURIComponent(id)}`, { method: "DELETE" }),
  schedules: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/workflow-schedules`),
  workflows: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/workflows`),
  workflowRun: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/workflow-runs/${encodeURIComponent(id)}`),
  workflowRuns: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/workflow-runs?limit=20`),
  defineWorkflow: (ws, body) => request(`/workspaces/${encodeURIComponent(ws)}/workflows`, { method: "POST", body }),
  armSchedule: (ws, key, seconds, calendar) => request(`/workspaces/${encodeURIComponent(ws)}/workflow-schedules`, { method: "POST", body: { workflow_key: key, interval_seconds: seconds, ...(calendar || {}) } }),
  disarmSchedule: (ws, key, seconds) => request(`/workspaces/${encodeURIComponent(ws)}/workflow-schedules/disarm`, { method: "POST", body: { workflow_key: key, interval_seconds: seconds } }),
  schedulerStatus: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/workflow-scheduler`),
  workflowTick: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/workflow-tick`, { method: "POST", body: { drive: true } }),
  cancelWorkflowRun: (ws, id) => request(`/workspaces/${encodeURIComponent(ws)}/workflow-runs/${encodeURIComponent(id)}/cancel`, { method: "POST" }),
  billing: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/billing`),
  billingCheckout: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/billing/checkout`, { method: "POST" }),
  billingPortal: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/billing/portal`, { method: "POST" }),
  aiUsage: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/ai-usage`),
  setAiLimit: (ws, value) => request(`/workspaces/${encodeURIComponent(ws)}/ai-usage/limit`, { method: "PUT", body: { monthly_cap_units: value } }),
  aiStatus: (ws) => request(`/workspaces/${encodeURIComponent(ws)}/ai/status`),
  overview: (ws, windowSeconds = 86400) => request(`/workspaces/${encodeURIComponent(ws)}/monitoring/overview?window_seconds=${windowSeconds}`),
};
