# Email and password reset (B5)

Email is **off by default** (`EMAIL_BACKEND=disabled`). With it off, nothing is sent and the "Forgot your password?" form tells the person plainly that reset by email is not available.

## What exists
- `app/email/sender.py`: the one way the app sends email. Backends: `disabled`, `smtp`, `console` (development only).
- Password reset: `POST /auth/forgot-password` and `POST /auth/reset-password`, plus the sign-in page link and the `/reset-password` page.
- A heads-up email "your password was changed" after a reset or a password change (only when email is on).
- B6 will add email verification, invites and approval alerts on this same sender.

## Set it up (any provider with SMTP)
Resend, Postmark, Amazon SES, SendGrid or your own server all work through SMTP.
1. Verify your sending domain with the provider (add the SPF and DKIM records it gives you). Without this, mail lands in spam.
2. Set on the **API** service (and the scheduler worker if you copy all variables): `EMAIL_BACKEND=smtp`, `EMAIL_FROM`, `SMTP_HOST`, `SMTP_PORT`, `SMTP_USERNAME`, `SMTP_PASSWORD`, `SMTP_SECURITY`, and `FRONTEND_URL` (the reset link points there). Typical: port 587 with `starttls`, or 465 with `ssl`.
3. Restart. A missing or inconsistent value stops the app at start with a clear message instead of failing on the first reset.
4. Run the checks in `docs/REAL_WORLD_CHECKS.md` section 8b.

For local development use `EMAIL_BACKEND=console`: messages are written to the log (never allowed in production, because the log would then hold reset links).

## How the reset is protected
- The link carries a random 256-bit token in the URL fragment (`#token=...`), so it is never sent to a server or logged. The page removes it from the address bar after reading it.
- Only a SHA-256 hash is stored. A link works **once**, expires after `PASSWORD_RESET_TTL_MINUTES` (default 30), and a newer request cancels older links.
- The answer to "forgot password" is identical whether or not the address has an account, and the email is sent after the answer, so timing does not tell either.
- Limits: one reset email per account per minute and five per hour; the auth request limit per address also applies.
- A successful reset signs the person out on **every** device. A disabled or erased account cannot be reset.
- Delivery failures are logged as a short code only, never the address, subject or body.

## Limits to know
- Nothing is queued: a send happens right after the response, with one try. A provider outage means no email for that request (the person can ask again).
- Not tried against a real provider here, only against a simulated SMTP server in tests.
- A person locked out by too many wrong sign-ins stays locked until the lockout window ends, even after a reset.
- Email addresses are not verified yet (B6), so a reset goes to whatever address the account was registered with.


## Email verification (B6a, migration 0027)

- New accounts get a confirmation email at registration (only when email is set up; a failed send never fails registration). Signed-in people can ask for another with `POST /auth/verify-email/request` (one per minute, five per hour per account).
- The link opens `FRONTEND_URL/verify-email#token=...` (the token is in the fragment) and the page posts it to `POST /auth/verify-email`. It works once, expires after `EMAIL_VERIFICATION_TTL_MINUTES` (default 1440), and is tied to the address it was sent to.
- Only a SHA-256 hash is stored (`email_verification_tokens`); it is deleted with the account. `users.email_verified_at` is set only by that link.
- Nothing is blocked by an unconfirmed address yet. `/auth/me` and `/auth/register` return `email_verified`.
- The `/verify-email` page (B6d) opens the emailed link: no sign-in needed, one click, and the token is removed from the address bar. The Account page shows whether the address is confirmed and can send a new link.

## Team invitations (B6b, migration 0028)

- `POST /workspaces/{id}/invites` (admins and owners; a role above your own is refused) emails a link to `FRONTEND_URL/accept-invite#token=...`. It needs email set up (otherwise 503: add the person directly instead).
- The link works once and expires after `INVITE_TTL_DAYS` (default 7). A newer invite to the same address replaces the older one; one email per address per minute; at most 50 pending per workspace. `GET` lists pending ones (never a token); `DELETE .../{invite_id}` revokes one.
- `POST /invites/accept` needs a signed-in account whose address **is the invited one and is confirmed** (B6a). It also fails if the inviter has since lost admin rights. An invitation never changes an existing member's role.
- Pages (B6d): the Team page has an **Invite by email** form with the waiting invitations and a Revoke button (the older "Add someone" form stays for when email is off). The emailed link opens `/accept-invite`: if signed out, the sign-in page shows first and the link survives it; it then shows the workspace and role and a Join button. An unconfirmed invitee is told to confirm first and can request the email from that page.
- Only a SHA-256 hash is stored. The activity trail records `invite.created`, `invite.revoked` and `invite.accepted` without any address.

## Approval alerts (B6c, migration 0029)

- After every pass, the **scheduler worker** (not the API) emails each workspace's owners and admins whose address is confirmed when AI actions are waiting for approval. The email says how many and links to the sign-in page; it never contains the actions' details.
- At most one email per person per workspace per `APPROVAL_ALERT_GAP_MINUTES` (default 15); approvals arriving in between join the next email. Turn off with `APPROVAL_ALERTS_ENABLED=false`.
- Each approval is marked (`approvals.alert_sent_at`) before sending, so nobody is told twice; a failed send is not retried (the Approvals page still shows it). With email off nothing is marked, so enabling email later alerts about whatever still waits. Decided and expired approvals are never counted.
- Without the worker running, no alerts go out (see `docs/DEPLOY_VERCEL.md`).
- No per-person opt-out yet: everyone who is an owner or admin is included.

## Allowance and payment emails (C3, migration 0030)

- **AI allowance** (scheduler worker): at `AI_USAGE_WARN_PERCENT` (default 80) of the tightest cap, owners and admins with a confirmed address get one email; when the allowance is used up they get a second one saying AI requests are paused until the month resets. Each is sent at most once per workspace per month (`usage_alerts` records it before sending). Going straight to full sends only the "used up" email, and raising the limit later in the month does not send a warning again. Switch off with `USAGE_ALERTS_ENABLED=false`.
- **Payments** (API, only from a signature-verified Polar webhook, owners only): "a payment did not go through" when a paid workspace turns past due; "your plan was renewed" when an active plan's period moves forward (a brand-new subscription is not a renewal); "your paid plan has ended" when a paid plan stops being paid. The same state arriving again sends nothing. Cards and invoices stay with Polar, which also sends its own receipts.
- Emails carry the workspace name, percentages and dates only: no prompts, answers, actions or payment details. A failed or unavailable email never changes a webhook answer or a plan.

## Opting out of alert emails (C10)

Every person can switch off, for their own address only:

- **Approval alerts** (`email_approvals`): "AI actions are waiting for approval".
- **Allowance alerts** (`email_usage`): the 80% warning and the "used up" email.

Both default to on, so nothing changes for existing accounts. Set them on the Account page or with `GET/PUT /auth/email-preferences` (sign-in required, only the switches you send change, any other field is refused).

**No switch on purpose:** payment-problem emails (failed payment, renewal, plan ended) always go to confirmed workspace owners, because missing one can cost a workspace its plan. Confirmation, password-reset and invitation emails are also unaffected, since the person asked for them.

A real change writes an `email_preferences_changed` entry in the person's own account activity (no content). Setting a switch to the value it already has writes nothing. The switches are part of the person's own data export. Migration 0033 adds the two columns; it needs no backfill.

## Retry for failed emails (C11)

Every email goes through one function, which now retries a **temporary** failure (a timeout, a refused connection, a busy provider):

- `EMAIL_SEND_ATTEMPTS` (default 3, range 1 to 5): total tries per message. `1` turns retrying off.
- `EMAIL_RETRY_DELAY_SECONDS` (default 1, range 0 to 30): the wait before the second try, doubling after that. With the defaults a message that keeps failing costs about 3 seconds in total, then is given up.
- **Not retried:** wrong credentials, a refused sender or recipient address, an unsupported or malformed message. Repeating those cannot help.
- Emails sent from a request (reset, confirmation, invitations, payment notices) are sent in the background, so the person never waits. The worker's alerts do wait, so a long provider outage slows a worker pass by about 3 seconds per recipient.
- The log holds a short failure code and the number of tries, never the address, subject or body.

**Limits:** nothing is stored between tries, so an outage longer than a few seconds still loses the email, and the approval and allowance alerts are marked as sent before sending (so they are not repeated either). A provider that accepted a message but timed out before saying so can cause one duplicate. A stored outbox that survives a restart would fix both, and is not built.
