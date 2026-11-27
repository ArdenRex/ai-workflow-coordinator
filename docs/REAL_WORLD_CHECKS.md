# Real-world checks (C2)

Everything up to B4 was proven by tests and a simulated provider. This is the short list of things only a real deployment can prove. Do them in order on a **staging** copy (own database, Polar **sandbox**), tick each one, and fix findings before a customer sees it.

## 1. Automated, against the deployed API (5 minutes)
```
python scripts/preflight.py https://<api> --smoke --two-company --features --check-migrations
```
Add `--expect-worker` once the scheduler worker is deployed (step 3). Exit code 0 = every gate passed. It creates throwaway users named `preflight-...@example.com` (delete them with Account > Delete my account if you like). It never prints tokens, passwords or response bodies.

| Gate | Proves |
|---|---|
| G1-G9 | database reachable and at the migration head, no public API docs, security headers, 401 without a token, CORS, no echo of input |
| S1-S6 | register, workspace, monitoring, activity, logout revokes the token |
| I1-I4 | company B is refused on every one of company A's workspace endpoints (including usage, billing, export, scheduler) and cannot change its limits, start its checkout or delete it |
| N1-N5 | AI usage, billing state, an unsigned billing event refused, export holds no secret-looking field, scheduler status (and the worker running, with `--expect-worker`) |

## 2. PostgreSQL (migrations and the backend suite have now run once on a scratch PostgreSQL 16; your real host is still untested)
Already done on PostgreSQL 16 (local scratch server, not Railway): all migrations apply from empty (now to `0035`), `alembic check` shows no model/migration drift, and the whole backend suite was run against it. That run found one real bug (PG1: a NUL character in an address or body caused a 500, fixed). Still to do on YOUR host:
- [ ] On a **scratch** database: `alembic upgrade head` finishes with no error; `alembic current` shows `0035`.
- [ ] `alembic downgrade -1` then `alembic upgrade head` works once (proves the newest migration reverses).
- [ ] Do the backup and restore drill in `docs/BACKUP.md` once; confirm the restored copy answers `/ready` and a login works.

## 3. Scheduler worker (second service)
- [ ] Add a service from the same repo, start command `python -m app.workflows.ticker`, same environment variables as the API. Run exactly **one**.
- [ ] After a minute, Recurring tasks shows "Scheduler running".
- [ ] Create a recurring task with a short interval, wait: it starts by itself and a result appears.
- [ ] Stop the worker; after about three intervals the page shows "Scheduler not running". Start it again; it recovers.

## 4. Billing (Polar **sandbox**, `POLAR_API_BASE=https://sandbox-api.polar.sh`)
- [ ] Owner: Billing > Upgrade opens a polar.sh checkout. Pay with Polar's sandbox test card (see Polar's sandbox docs). Back on Billing the plan turns **Paid** within seconds (the webhook did it).
- [ ] The AI allowance on Billing and AI usage changes from the free cap to the paid cap.
- [ ] Manage billing opens the customer portal; cancel there. The page shows "ending" with the end date; at period end it turns Free.
- [ ] Repeat with a card that fails: the page shows the payment problem and does not grant a plan on first failure.
- [ ] Try to delete the paid workspace: refused until cancelled.
- [ ] In Polar's webhook log every delivery shows 200. A 401 means the signing secret is wrong.
- [ ] An admin (not owner) sees the plan but no Upgrade button.

## 5. AI limits
- [ ] AI usage > set your own limit to `1000`; run one goal. The next AI request answers "used its monthly AI allowance" and the page shows "Limit reached". Raise or remove the limit and it works again.
- [ ] A recurring task in a workspace over its limit stays "Due" and nothing is fired; it resumes after the limit is lifted.

## 6. Live accounts (what tests cannot see)
- [ ] Connect a real Google, Slack, HubSpot and Asana account (whichever you will sell). Read works; a write waits for approval; after approval it runs once and appears in Activity.
- [ ] A rejected approval does nothing and the plan stops with a clear reason.

## 7. Two real companies
- [ ] Two real accounts in two workspaces: B pastes A's workspace URL or id and sees "not found". (The preflight did this by API; this is the same by eye.)

## 8. Phone and themes
- [ ] On a real phone: sign in, open the Menu, approve something, open Billing and AI usage. Check Dark, Light and Match my device. Tables scroll inside their card; nothing sideways on the page.

## 8b. Email and password reset (after you set EMAIL_* , docs/EMAIL.md)
- [ ] Send yourself a reset: sign-in page > Forgot your password? The email arrives (check spam), from the right sender, with a link to your app.
- [ ] The link sets a new password once; opening it again says it is invalid or expired; the old password and old sessions no longer work.
- [ ] An address with no account gets the same on-screen answer and no email.
- [ ] Your provider's domain checks (SPF, DKIM) pass, so reset emails do not land in spam.

## 8c. Confirmation, invitations and approval alerts (B6; needs email, the worker, and two real inboxes)
- [ ] Register a new account: a confirmation email arrives; the link opens `/verify-email`, says confirmed, and the Account page now says "confirmed". Opening the link again says it is invalid or expired.
- [ ] Team > Invite by email to a second address: the email arrives with your workspace name. With that person signed out, the link shows sign-in first, then "Join workspace"; after joining they see the workspace. The same link a second time is refused.
- [ ] Sign in as a *different* account and open that invitation link: it is refused. An invitee who never confirmed their address is told to confirm first.
- [ ] Revoke a waiting invitation and open its link: refused. An invitation to someone already on the team says so.
- [ ] Make an AI action wait for approval (a policy that requires it): within a few minutes each owner/admin with a confirmed address gets ONE email with only a count; a viewer or member gets none; a second approval within 15 minutes joins the next email, not a new one.
- [ ] Stop the scheduler worker and create an approval: no alert goes out (alerts need the worker).

## 9. Your data
- [ ] Download my data, open the file, confirm no password or key in it. Delete a throwaway account and a throwaway workspace.

## Record the result
Note date, environment, who ran it, and each unticked line with what you saw. Do not launch with an unticked line in sections 2, 4 or 7.

## Still not covered by anything here
Load testing, an external security review, external email deliverability testing, and Google's app verification.
