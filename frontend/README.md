# ACEDEN AI OS: web interface (Step F1)

React 18 with `react-scripts`, no other runtime dependencies. Design tokens come from the AI Workflow Coordinator.

## Run
```
cd frontend
npm install
npm start            # http://localhost:3000, proxies API calls to http://localhost:8000
npm test             # unit tests for session storage and error text
npm run build        # production build (CI=true makes lint warnings fatal, as on Vercel)
```

## F1 contents
Register, sign in with an optional **remember me for 30 days**, sign out (ends the session on every device), change password, recent account activity. The other sidebar items are placeholders for F2 to F5.

## F2 contents
- A workspace picker in the sidebar (the choice is remembered in `localStorage`; it is only an id), and a "create your first workspace" screen for new accounts.
- **Connections:** list the workspace's systems with a status (Working, Test failed, Not tested, Revoked), a **Test** button, **Replace secret** and **Revoke**, and a "Connect a system" form for Slack, HubSpot, Asana, Gmail, Google Calendar, Aceden and an AI model.
- Buttons follow the user's permissions: a member with read-only access sees the list but no Connect, Replace or Revoke controls. The server enforces the same rules.
- The form only sends secrets in the `secret` field, never in `config`. The address must be https, and the suggested addresses are editable defaults.
- "Allow the AI to make changes" is off by default and maps to `allow_write`.

## F3 contents
**Goals & plans** page: type a goal, the AI proposes a plan (nothing runs yet), you review the steps (agent, instruction, dependencies) and choose **Approve and run** or **Discard**. A running plan shows step progress and refreshes every 3 seconds until it finishes; plans can be cancelled. Steps that need a human approval show as "Waiting for approval" (the approval inbox arrives in F4).
- If the AI needs more information, or finds nothing to do, the page says so and no plan is created.
- A goal is sent with an idempotency key, so a double click does not create two plans. Editing the goal creates a new key.
- The API deliberately returns no goal or instruction text for stored plans, so the recent-plans list shows time, step count and status only. The goal and steps you just reviewed are held in the page only until you run or discard them.
- Planning needs an **AI model** connection (Connections page); without one the page shows the API error and points there.

## Sessions
- Without "remember me" the token is kept in `sessionStorage` and disappears when the tab closes.
- With it, the token is kept in `localStorage` for the lifetime the API issued (`REMEMBER_ME_TTL_DAYS`, default 30, set on the server). The page removes an expired entry and never sends it.
- Signing out or changing the password invalidates every token on the server.
- Trade-off: any script running on the page can read `localStorage`. The app has no third-party scripts and renders all API text as plain text, but keep it that way.

## Deploy (Vercel)
- Set `REACT_APP_API_URL` to the API origin, **and** add the frontend origin to the API's `ALLOWED_ORIGINS` (production refuses `*`). Alternatively leave `REACT_APP_API_URL` empty and add rewrites for `/auth/*` and the other API prefixes to the API host in `vercel.json`.
- The API must run on a container host, not on Vercel functions (see docs/LAUNCH.md).
- Billing, trials and subscription gates from the Coordinator are not part of the AI OS yet.

## F4 contents
Approvals page (sidebar): an inbox of requests that wait for a person, with risk level, who asked, expiry, and a "Review details" view of exactly what the AI wants to do. Approvers can Approve (asks to confirm) or Reject with an optional note. Anyone else sees only their own requests, without details. Auditors also get an Activity tab (the workspace audit trail in plain words). Approving does not run anything: go back to Goals & plans (or the run) to continue it.
Also fixed: the UI now understands wildcard permissions (`connection:*`, `*`), which is how admins and owners are stored.

## F5 contents
Monitoring page (sidebar, admins and owners): the four headline numbers (completed, pending approval, in progress, failed), firing alerts and a plain-words "needs attention" list, connection health, action statistics with recent failures, and automation health. A time window selector (hour, 24 hours, 7 days) and a 30-second refresh. It reads the existing `GET /monitoring/overview`. The old paste-a-token page at `/dashboard` on the API is unchanged and still works for operators.


## U1
Connections no longer lists "AI model" with everyday systems. It shows one plain sentence about the AI (from `/ai/status`) and an **Advanced: use your own AI** section.

## U2
Home shows a "Getting started" checklist (name your company, connect your first system, ask the AI for something). Steps are offered only when the role can do them, it reads existing endpoints only (`/credentials`, `/plans?limit=1`), and it disappears when done or when hidden (a per-workspace flag in localStorage).

## U3
Plain language: `src/language.js` turns action ids into sentences ("The AI wants to send an email."), each page has a one-line explanation, activity rows say "You" / "A team member" instead of ids, and `errorText` (api.js) tells people what to do next. Server details are still never shown for 5xx errors other than 502/503, whose messages are fixed generic texts.

## U4
Goals has a "Quick tasks" card (What needs my attention? / What changed this week? / Show qualified leads / Prepare tomorrow's meetings). The server owns the wording (`GET /plans/templates`); the page sends the goal with its template key. Plan history shows the task title, or "Your own goal" for custom goals (their text is never stored).

## U5 and U5b
"Connect with one click" appears on Connections when the operator has configured a provider (`/oauth/providers`). The browser is sent to the provider and comes back with `?connected=` or `?connect_error=`, shown as one sentence. HubSpot and Asana are also one-click (U5b); Asana accounts with several workspaces are pointed to the key form. See `docs/OAUTH.md`.

## A1: approve and run in one step
A plan that stops for an approval now carries on without a trip back to Goals. Only the person who started a plan can continue it, and goal and step text is never stored on the server, so the continuing happens in that person's browser: the Goals page keeps the reviewed goal and steps in memory, checks `GET /approvals` every 5 seconds, and when every approval the plan waits for has left PENDING (approved, rejected or expired) it sends the same `POST /plans/{id}/run` the "Approve and run" button sends. The server still re-checks the approval and the exact approved input. A plan that is still undecided simply stays waiting.
- It stops by itself when the plan finishes, after 6 automatic tries, or when the page is left. "Continue now" always works.
- If the page was closed or reloaded, the goal text is gone. The plan then says it can only continue from the page where it was started; cancel it and ask again once the approval is decided.
- If an approval cannot be matched in the list, nothing is run automatically.
- The Approvals page tells the approver what happens next after Approve or Reject.

## A2: Team page and real names
- **Team** (sidebar, everyone): lists people by name with their role and a plain-language description of each role. People with `member:manage` (admins and owners) can also add someone, change a role, or remove someone. The server still enforces every rule (grant only up to your own role, never touch someone above you, always keep one owner); the page only hides controls that cannot work. You cannot change or remove yourself here, so nobody locks themselves out by mistake.
- **Adding someone** needs an account that already exists (there is no email invitation yet). The page tells the admin to ask the person to sign up first.
- **Names:** the Activity tab and the approval inbox now show names from `GET /workspaces/{id}/members` (readable by every member). Someone who was removed shows as "A former team member". If the team list cannot be loaded the page says "A team member" rather than guessing.
- Uses only existing endpoints; no backend, migration, or setting changed.

## A3: results of a finished plan
When a plan has finished and you started it, the plan details show a **Result** section: one readable card per finished step. The four ready-made tasks (what needs attention, what changed, qualified leads, meetings) have their own layouts; any other tool's output is shown as plain "label: value" lines. A step that produced nothing says why in words. Text that came from an outside system (a subject line, a lead name) is shown as plain text with a note that it is not an instruction. Admins who open someone else's plan see its progress but not its result.

## A4: in-app notifications
A "Notifications" entry in the sidebar (with an unread badge) and a count badge on Approvals. It is built only from data the person can already read: approvals waiting for their decision, decisions on their own requests (last 7 days), and their own plans that failed (last 7 days). Plans are only looked up for roles with `agent:run`. The lists refresh every 30 seconds while the tab is visible. A failed lookup keeps the last list and shows no error. "Read" marks are kept per person and workspace in the browser (`aceden_ai_os_notif_read:<user>:<workspace>`, ids only, capped at 200). No backend change; nothing is sent by email or push, so people only see notifications while the app is open.

## A5: AI rules screen
"AI rules" in the sidebar (shown to roles with `policy:read`; only `policy:update` can save). It reads and writes the existing `GET|PUT /workspaces/{id}/policy`. The screen edits the autonomy level (1-5, in plain words), the limit on runs, the failure rule and owner-only approval of medium/high-risk requests. Choosing level 4 or 5 switches on the safeguards the server requires, with editable defaults. Because a save replaces the whole policy, the per-action settings (switched-off actions, always-ask actions, risk raises, pre-approved list) are sent back exactly as loaded; the page shows only their counts, as there is no action-catalog endpoint to pick from. Going below level 4 clears the pre-approved list, which the server refuses there. A stale version (409) reloads the latest rules and shows a plain message. The server stays the authority: the page only explains problems early.

## A6: Knowledge screen
"Knowledge" in the sidebar (roles with `memory:read`). Uses the existing memory API only. It shows everything the person may see, with kind, source ("Added by Ann", "From the document ...") and freshness (Current, Getting old, May be out of date, Expired), and the text on request. A search box ("What does the AI know about...?") uses `POST /memory/search`. Members and admins can add a note (ongoing work, or a private preference) with an optional forget-after time; admins can also add company knowledge and paste a document as plain text. Remove asks first and really deletes. Buttons follow the server's rules: company knowledge and documents need `memory:manage`, notes need `memory:write`. Document ids are generated from the title plus a random part. Not built: file upload (text only, like the API), editing an item or replacing a document in place, and short-term notes (the AI's own working notes are not listed for adding).

## A7: Recurring tasks screen
"Recurring tasks" in the sidebar (roles with `agent:run`; admins with `agent:manage` can change things). It uses the existing workflow routes only. A recurring task is a one-step workflow built from one of the server's ready-made tasks (`GET /plans/templates`, run by `insight_agent`) with a fixed interval: every day, week, 2 weeks or 30 days. Turning one on defines the workflow `recurring_<task>_<frequency>` (sending the same definition twice is a no-op) and then arms its schedule; Turn off disarms it; an off task can be turned on again. The page lists each schedule with its state (On, Due, Off and why), the next and last run, and the 20 most recent runs, with Stop for admins. **"Run due tasks now"** calls `POST /workflow-tick` for this workspace. Limits: intervals only (no weekday or time of day, the first run is one interval after turning on); no custom workflows; results of runs are not shown (only their state).

## A8: Audit export to CSV

The Activity tab (Approvals & activity) has a **Download as CSV** button for people with `audit:read` (admins and owners).

- It calls the existing `GET /workspaces/{id}/activity?limit=200`, so no backend, migration or setting changed. The server's 200-row cap is the export limit; when the cap is reached the page says older events are not included.
- Columns: `time_utc, event, event_code, who, who_id, action_code, risk, agent, reason, execution_id, event_id`. Only the fields the activity API already returns (codes and ids, never content).
- Text a spreadsheet could run as a formula (starts with `= + - @`, tab or return) gets a leading apostrophe. The file is UTF-8 with a BOM and CRLF lines so Excel opens it correctly.
- Names come from the team list; a removed person shows as "A former team member", and `who_id` keeps the raw id.
- Code: `src/auditExport.js`; tests: `src/auditExport.test.js`, `src/auditExport.render.test.js`.
- Not done: filtering by date or event type, exports beyond 200 events, and an audit entry for the export itself (both need a backend endpoint).

## A9: Mobile layout and dark/light theme

- **Theme:** Account > Appearance offers Dark (default, the look before A9), Light, and Match my device. Only the one-word choice is stored, in this browser (`aceden_ai_os_theme`). It is applied before the first paint from `src/index.js` via `src/appearance.js`, which sets `data-theme` on `<html>` and the browser bar colour. All colours are CSS variables in `src/theme.css`; the light values are under `:root[data-theme="light"]`. New styles should use the variables, not hex values. Light text colours were checked for at least 4.5:1 contrast against their backgrounds.
- **Phones (width 760px or less):** a sticky top bar with a Menu button (shows the waiting-approvals count while closed) opens the navigation; choosing a page closes it. Tables scroll sideways inside their card, tap targets are at least 40px, form fields use 16px text so iPhones do not zoom, and safe areas are respected (`viewport-fit=cover`). Reduced-motion settings are honoured.
- **Not done:** no real-device or real-browser check has been run (only unit/render tests and the production build), the theme does not follow you across devices, and the gradient buttons keep their white text on the ember colour in both themes (as before).
- Tests: `src/appearance.test.js`, `src/appearance.render.test.js`.

## A7b: scheduler status on Recurring tasks

The page shows "Scheduler running", "Scheduler not running" or "Scheduler not set up" from `GET /workspaces/{id}/workflow-scheduler` (see `docs/WORKFLOWS.md`). If the call fails the status line is hidden and nothing else changes. Helper: `schedulerStatus` in `src/recurring.js`.

## B1: Privacy Policy and Terms of Service

- Public pages at `/privacy` and `/terms` (no sign-in, no network calls), linked from the sign-in page, the Register form (agreement line) and the signed-in sidebar.
- The text is data in `src/legal/content.js`, built from `src/legal/config.js`, which reads `REACT_APP_COMPANY_NAME`, `REACT_APP_PRODUCT_NAME`, `REACT_APP_SUPPORT_EMAIL`, `REACT_APP_COMPANY_URL`, `REACT_APP_GOVERNING_LAW`, `REACT_APP_LEGAL_UPDATED` and `REACT_APP_BILLING_ENABLED` (see `.env.example`). Set `REACT_APP_SUPPORT_EMAIL` before launch; outside production the page shows a warning when it is empty.
- Payment wording appears only when `REACT_APP_BILLING_ENABLED=true`.
- The text describes what the product really stores and shares today (e.g. goal text is not kept, credentials are encrypted, sign-in records keep an IP address, no tracking cookies, Google Limited Use statement). When a later step changes what is stored or shared, update the text in the same step.
- **This is a working draft, not legal advice.** Have a lawyer review it, especially the governing law, liability limits and retention wording, before real customers and before Google app verification.
- Tests: `src/legal.test.js`, `src/legal.render.test.js`.

## B2: Your data (Account page)

`src/components/DataRights.jsx`: everyone can download their data and delete their account; owners (permission `workspace:delete`) also see Download workspace data and Delete this workspace. Deleting re-asks for the password (and the exact workspace name); buttons stay disabled until typed, the server checks again. After an account is deleted the local session ends with a notice; after a workspace is deleted the workspace list is reloaded. Helpers: `src/dataRights.js`. The Privacy Policy wording (retention, rights) was updated to match; keep them in step. Tests: `src/dataRights.test.js`, `src/dataRights.render.test.js`.

## B3: AI usage page
`/usage` ("AI usage" in the menu, admins and owners): this month's tokens and requests, the plan allowance (read-only), the workspace's own limit (set or clear with `policy:update`), and a day-by-day list. Pure helpers in `src/usage.js`. Limits are in tokens, not money.

## B4: Billing page
`/billing` ("Billing", admins and owners): plan, renewal and AI allowance; the owner can Upgrade or Manage billing (both go to a polar.sh link, nothing else is followed). Helpers in `src/billing.js`. Set `REACT_APP_BILLING_ENABLED=true` only together with `BILLING_ENABLED` on the API.
