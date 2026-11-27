# One-click connect (U5)

People click **Connect Gmail / Google Calendar / Slack** instead of pasting secrets. The provider's own page asks for consent, then sends the
browser back to `GET /oauth/callback`. The API swaps the one-time code for credentials and stores them **encrypted, exactly like pasted
ones** (same `credentials` table, same connectors, same tests). The web app only ever sees a short word in the address bar
(`?connected=gmail` or `?connect_error=cancelled`).

## What it does and does not do
- **Read-only by default.** The consent screen asks only for the connector's read scopes. "Also let the AI make changes" adds the write
  scopes the connector already allows (Gmail compose/send, Calendar events, Slack chat:write). A grant with any other scope is refused.
- **Single-use state.** `/start` stores a SHA-256 of a random state (10 minutes, one use). A replayed, expired or unknown state connects nothing.
- **Rights are re-checked at the callback**: the person must still be an active member with `connection:write`.
- **Nothing secret is logged, audited or returned.** Audit events (`oauth.connected`, `oauth.failed`) hold only the provider and a fixed code.
- **HubSpot and Asana (U5b).** Their access tokens expire within about an hour, so these connections store the refresh token and renew access
  themselves, through the same token manager as Gmail (connection config `auth: "oauth"` plus `oauth_url`). Connections made with a pasted
  token keep working exactly as before. Asana limits: the app's own scopes bound access (configure read-only scopes on the Asana app),
  and an account with several Asana workspaces cannot yet choose one (it is told to use the key form).
- The callback has no per-IP rate limit (the single-use state is the protection).

## Settings (all empty = feature off; a provider is shown only when its pair AND both URLs are set)
| Variable | Meaning |
|---|---|
| `OAUTH_REDIRECT_BASE` | public URL of this API. The redirect URI to register is `{OAUTH_REDIRECT_BASE}/oauth/callback` |
| `FRONTEND_URL` | public URL of the web app (where people land afterwards) |
| `OAUTH_GOOGLE_CLIENT_ID` / `_SECRET` | from Google Cloud |
| `OAUTH_SLACK_CLIENT_ID` / `_SECRET` | from the Slack app |
| `OAUTH_HUBSPOT_CLIENT_ID` / `_SECRET` | from the HubSpot developer app |
| `OAUTH_ASANA_CLIENT_ID` / `_SECRET` | from the Asana developer app |
In production both URLs must be https. An id without its secret (or the reverse) stops startup.

## What you must register (I cannot do this for you)
**Google (Gmail + Calendar)**
1. Google Cloud Console: create a project. Under *APIs & Services* enable the **Gmail API** and **Google Calendar API**.
2. *OAuth consent screen*: user type External, app name, support email, your privacy-policy and home-page URLs. Add the scopes
   `gmail.readonly`, `calendar.readonly`, `calendar.events.readonly`, and for changes `gmail.compose`, `gmail.send`, `calendar.events`.
3. *Credentials > Create credentials > OAuth client ID > Web application*. Add the authorised redirect URI
   `https://YOUR-API/oauth/callback` (it must match exactly). Copy the client ID and secret into the two Google settings.
4. While the app is in **Testing** you can add up to 100 test users, and (as I understand Google's rules) refresh tokens then expire after
   7 days, so test connections will need reconnecting. For everyone else the app must be published and **verified**. Gmail scopes are
   "restricted", so Google reviews the app and may require an annual third-party security assessment. This can take weeks. Check Google's
   current requirements before you promise a date.

**Slack**
1. api.slack.com/apps > *Create New App* > from scratch, pick a development workspace.
2. *OAuth & Permissions*: add the redirect URL `https://YOUR-API/oauth/callback`; Bot Token Scopes `channels:read`, `channels:history`
   and (only for changes) `chat:write`.
3. *Basic Information*: copy Client ID and Client Secret into the two Slack settings.
4. *Manage Distribution*: activate public distribution so other companies can install it. Slack's Marketplace listing is optional.

**HubSpot**
1. developers.hubspot.com: create a developer account and an *app* (this is a public/OAuth app, not a private app).
2. *Auth* tab: add the redirect URL `https://YOUR-API/oauth/callback`; scopes `crm.objects.contacts.read` (and `crm.objects.contacts.write` only if you want changes). Copy the Client ID and secret.
3. To let other companies install it, HubSpot may ask for the app to be listed or reviewed. Check HubSpot's current rules.

**Asana**
1. app.asana.com/0/developer-console: *Create new app*.
2. *OAuth*: add the redirect URL `https://YOUR-API/oauth/callback`. Choose read-only scopes only. Copy the Client ID and secret.
3. By default an Asana app can be authorised by people in your own organisation. Check Asana's current process for making it available to other organisations.

## Before you rely on it
Tested only against an in-memory fake of the providers: use a test Google account and a test Slack workspace for one full round trip
(connect, press Test, disconnect) before showing it to a customer.
