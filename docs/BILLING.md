# Billing with Polar (B4)

One subscription per **workspace**, one paid plan. Off by default: with `BILLING_ENABLED=false` nothing changes and `AI_PLATFORM_MONTHLY_CAP_UNITS` stays the only platform AI cap.

## Set up (do this in Polar first, use the sandbox before live)
1. In Polar create a **product** (one recurring price). Copy its id into `POLAR_PRODUCT_ID`.
2. Create an **organization access token** -> `POLAR_ACCESS_TOKEN`.
3. Add a **webhook endpoint**: `https://<your-api>/billing/polar/webhook`, JSON format, events: `subscription.created`, `subscription.updated`, `subscription.active`, `subscription.canceled`, `subscription.uncanceled`, `subscription.revoked`. Copy its signing secret -> `POLAR_WEBHOOK_SECRET`.
4. Set `FRONTEND_URL` (checkout and portal send people back to `<FRONTEND_URL>/billing`), `POLAR_API_BASE` (`https://sandbox-api.polar.sh` for the sandbox), then `BILLING_ENABLED=true` and, on the frontend host, `REACT_APP_BILLING_ENABLED=true`, and rebuild.
5. Set `AI_FREE_MONTHLY_CAP_UNITS` and `AI_PAID_MONTHLY_CAP_UNITS` (0 = no cap). Rename the product and organization in Polar as you wish; the code only uses ids.

Billing on with any of token, secret, product id or `FRONTEND_URL` missing **stops the app at start**: a half-set payment setup never silently grants or denies plans.

## How it works
- Only the workspace **owner** can start checkout or open the customer portal (`billing:manage`). Admins can see the plan (`workspace:update`).
- Checkout calls `POST /v1/checkouts/` with the product, `external_customer_id` = the workspace id and the owner's email. Portal calls `POST /v1/customer-sessions/`. Only an https link on a `polar.sh` host is ever returned to the browser.
- **The plan changes only when a verified webhook says so.** Coming back from checkout, or any call from the browser, grants nothing.
- Webhook signature: Standard Webhooks (`webhook-id`, `webhook-timestamp`, `webhook-signature`), HMAC-SHA256 over `id.timestamp.body`, 5-minute window, constant-time compare. Both of Polar's key styles (secrets made before and after 8 Sept 2026) are accepted, so rotating needs no change. A missing secret returns 503; a bad signature returns 401; neither is skipped, and nothing is applied.
- Events are matched by the Polar customer's external id (the workspace id), falling back to checkout metadata. Another product, an unknown workspace, an unknown status or a non-subscription event is ignored with a 200 (so Polar does not retry for days). An event older than the stored one (by Polar's `modified_at`) is ignored.
- Paid = status `active`, `trialing` or `past_due` (Polar is retrying the card; the page shows a payment warning). `canceled`, `unpaid`, `revoked`, `incomplete*` and anything unknown = free.
- Plan sets the AI allowance: billing on -> free or paid cap; billing off -> the single operator cap. See `docs/AI_USAGE.md`.
- A workspace with a paid plan **cannot be deleted** (409) until it is cancelled under Billing, so nobody keeps paying for an erased workspace.
- Data: `workspace_subscriptions` (migration 0025) holds Polar ids and plan state only, never card data. The export shows status and dates but not Polar ids. It is erased with the workspace. Plan changes are audited (`billing.subscription_changed`).

## Reused from your old software, and what was deliberately not
Reused: the Polar checkout, portal and webhook shape. Not reused: marking a user active when Polar is not configured, skipping the signature check when the secret is missing, swallowing verification errors, and per-user billing. All four are the opposite here.

## Limits to know
- Not tried against Polar's live or sandbox servers: the code is tested with a simulated Polar. **Run one sandbox purchase, a cancel and a failed card before going live.**
- One paid plan only; no seats, usage-based charges, trials of your own, coupons or invoices screen (Polar's portal handles invoices and cards).
- Tokens are not tied to what a customer pays: the AI cap is a number you choose.
- If Polar's webhook never arrives, a paid customer stays on the free plan until it does. Use Polar's dashboard to resend the event.
- Refunds and cancellations are done in Polar; this service follows what the webhook reports.
- Not tried on PostgreSQL (migration 0025).

## Emails to owners (C3)
Verified webhook transitions email the workspace owners (confirmed address only): payment failed, plan renewed, paid plan ended. See `docs/EMAIL.md`. Polar still sends its own receipts and invoices.

## Renewal reminder (C15)

The scheduler worker emails the confirmed **owners** of a workspace once before a paid plan renews:

- **When:** the workspace's plan is `active` and its current period ends within `RENEWAL_REMINDER_DAYS` (default 7, range 1 to 30). The period end comes from Polar's verified webhook.
- **What it says:** "renews on <date>" with nothing needed from the owner, or, if the plan was set to end at the period end (cancelled), "will stop on <date>" and that the workspace then moves to the free plan with its data kept. Workspace name and date only: no price, no card detail. The subject has no workspace name.
- **Once per period:** `workspace_subscriptions.renewal_reminded_for` stores the period end already reminded about, set with a single conditional UPDATE *before* sending, so two workers cannot both send. When the plan renews the period end moves, so the next cycle gets its own reminder. A failed send is not repeated (the email retry in C11 covers brief provider blips).
- **No confirmed owner:** the workspace is skipped *without* being marked, so an owner who confirms inside the window still gets it.
- **Not covered:** trials (`trialing`), past-due plans (the failed-payment email covers those), and plans that are no longer active. Polar still sends its own receipts and invoices.
- **No per-person switch**, like the other payment emails (C10): only owners get it, and missing it can cost a surprise charge or a lapse.
- **Needs the worker:** it runs as part of each scheduler pass, so it only goes out while the worker is running (see docs/OPERATIONS.md). It needs email set up, `FRONTEND_URL` set and `BILLING_ENABLED=true`. `RENEWAL_REMINDERS_ENABLED=false` turns it off.
- **Migration 0034** adds one nullable column; no backfill. Existing subscriptions already inside their window get a reminder on the first pass after the upgrade.
