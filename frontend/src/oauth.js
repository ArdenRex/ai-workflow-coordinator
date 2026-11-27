// One-click connect helpers (U5). The browser only ever sees the provider's consent URL and, on the way back, a short
// word in the address bar. No code, token or secret passes through the web app.
export const goTo = (url) => window.location.assign(url);

const LABELS = { gmail: "Gmail", google_calendar: "Google Calendar", slack: "Slack", hubspot: "HubSpot", asana: "Asana" };
const ERRORS = {
  cancelled: "You cancelled, so nothing was connected.",
  invalid_state: "That connection link expired or was already used. Please start again.",
  not_allowed: "Your role does not allow connecting systems. Ask an admin of your company.",
  too_much_access: "The system asked for more access than the AI is allowed to use, so nothing was connected.",
  no_refresh_token: "Google did not finish the connection. Please try again.",
  provider_refused: "The system did not accept the connection. Please try again.",
  provider_error: "The system sent an unexpected answer. Please try again in a few minutes.",
  choose_workspace: "Your Asana account belongs to several workspaces (or none). Please use the key form below for now.",
  name_taken: "You already have several connections with that name. Remove one you no longer use and try again.",
};

// "?connected=gmail" or "?connect_error=cancelled" -> a banner, or null.
export function connectBanner(search) {
  const q = new URLSearchParams(search || "");
  const ok = q.get("connected"), bad = q.get("connect_error");
  if (ok) return { tone: "ok", text: `${LABELS[ok] || "Your system"} is connected. Press Test below to check that it works.` };
  if (bad) return { tone: bad === "cancelled" ? "warn" : "err", text: ERRORS[bad] || "The connection did not finish. Please try again." };
  return null;
}
export const providerLabel = (id) => LABELS[id] || id;
