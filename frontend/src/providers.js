// What the "Connect a system" form offers. Base URLs are suggestions the user can edit; the server validates everything again.
export const PROVIDERS = {
  slack: { label: "Slack", domain: "Chat", base: "https://slack.com/api", secretLabel: "Bot token", write: true, help: "Easier: use the one-click button above if it is shown. Otherwise create a Slack app, add the channels:read and channels:history scopes, install it to your workspace and copy its Bot User OAuth Token (starts with xoxb-)." },
  hubspot: { label: "HubSpot", domain: "CRM", base: "https://api.hubapi.com", secretLabel: "Private app token", write: true, help: "Easier: use the one-click button above if it is shown. Otherwise, in HubSpot look under Settings, Integrations, Private Apps. Create a private app with read access to contacts and deals, then copy its access token." },
  asana: { label: "Asana", domain: "Projects", base: "https://app.asana.com/api/1.0", secretLabel: "Personal access token", help: "Easier: use the one-click button above if it is shown. Otherwise, in Asana open your profile settings, look for Apps or Developer Apps, and create a personal access token. The workspace ID is the number in your Asana address.", fields: [{ key: "workspace_gid", label: "Asana workspace ID (digits)", required: true }] },
  gmail: { help: "Easier: use the one-click button above if it is shown. Otherwise paste client_id:client_secret:refresh_token from your Google Cloud project.", label: "Gmail", domain: "Email", base: "https://gmail.googleapis.com", secretLabel: "client_id:client_secret:refresh_token", write: true, oauth: true },
  google_calendar: { help: "Easier: use the one-click button above if it is shown. Otherwise paste client_id:client_secret:refresh_token from your Google Cloud project.", label: "Google Calendar", domain: "Calendar", base: "https://www.googleapis.com", secretLabel: "client_id:client_secret:refresh_token", write: true, oauth: true },
  aceden: { label: "Aceden", domain: "Business system", base: "", secretLabel: "API token" },
  llm: { label: "Your own AI", domain: "Optional", advanced: true, base: "", secretLabel: "API key", fields: [{ key: "model", label: "Model name", required: true }] },
};
export const PROVIDER_IDS = Object.keys(PROVIDERS);
// Everyday systems only. "Your own AI" is advanced: the platform provides the AI, so most users never need it.
export const BASIC_PROVIDER_IDS = PROVIDER_IDS.filter((id) => !PROVIDERS[id].advanced);
export const ADVANCED_PROVIDER_IDS = PROVIDER_IDS.filter((id) => PROVIDERS[id].advanced);

// One plain sentence for GET /ai/status. Never mentions keys, models or addresses.
export function aiStatusText(s) {
  if (!s) return "";
  if (s.source === "workspace") return { text: "Your workspace uses its own AI connection.", tone: "ok" };
  if (s.ready) return { text: "The AI is provided for you. There is nothing to set up.", tone: "ok" };
  return { text: "The AI is not set up yet. Please contact your workspace administrator.", tone: "bad" };
}

// Form values -> the API's { provider, name, secret, config } body, or { error } with a readable message.
export function buildConnection(provider, form) {
  const p = PROVIDERS[provider];
  if (!p) return { error: "Choose a system to connect." };
  const name = (form.name || "").trim();
  const secret = form.secret || "";
  const baseUrl = (form.base_url || "").trim();
  if (!/^[A-Za-z0-9][A-Za-z0-9 _.-]{0,63}$/.test(name)) return { error: "Name must be 1-64 characters: letters, digits, space, . _ -" };
  if (!/^https:\/\/[^\s/]+/.test(baseUrl)) return { error: "Address must start with https://" };
  if (!secret.trim()) return { error: `${p.secretLabel} is required.` };
  if (p.oauth && secret.split(":").length !== 3) return { error: "Use the form client_id:client_secret:refresh_token." };
  const config = { base_url: baseUrl };
  for (const f of p.fields || []) {
    const v = (form[f.key] || "").trim();
    if (f.required && !v) return { error: `${f.label} is required.` };
    if (v) config[f.key] = v;
  }
  if (p.write) config.allow_write = !!form.allow_write;
  return { body: { provider, name, secret, config } };
}

export const statusOf = (c) =>
  !c.is_active ? { text: "Revoked", tone: "off" }
    : c.last_test_ok === true ? { text: "Working", tone: "ok" }
      : c.last_test_ok === false ? { text: "Test failed", tone: "bad" }
        : { text: "Not tested", tone: "warn" };
