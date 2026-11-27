# Data export and deletion (B2)

Four endpoints, all in `app/api/privacy.py`, with the logic in `app/privacy/`.

| Endpoint | Who | What |
|---|---|---|
| `GET /auth/me/export` | any signed-in person | JSON download of what the Service holds about that one person, across workspaces |
| `DELETE /auth/me` | the person; password required | erases the account |
| `GET /workspaces/{id}/export` | owner (`workspace:export`) | JSON download of the workspace's data |
| `DELETE /workspaces/{id}` | owner (`workspace:delete`); password + exact workspace name | deletes the workspace and everything in it |

Both deletes re-check the password (throttled exactly like login), so a stolen session alone cannot delete anything. Admins, members and viewers get 403; non-members cannot tell the workspace exists.

## What an export contains
Built from **explicit per-table column allow-lists** (`EXPORT_COLUMNS` in `app/privacy/export.py`), then passed through the audit redactor. Never exported: credential config and ciphertext, password hashes, one-time OAuth handshake values, plan/run step bookkeeping, and (in the workspace export) other people's private preferences. Each table is capped at `PRIVACY_EXPORT_MAX_ROWS` (default 5000, newest first); a cut table is named under `meta.truncated`. A workspace export is recorded in the workspace audit trail (`workspace.exported`); an account export is recorded as a sign-in-style event (`data_exported`).

## What deleting does
- **Workspace: hard delete.** Every table with a `workspace_id` column is emptied for that workspace, children before parents, then the workspace row. Found from the schema, so later tables are covered automatically. The deleting owner gets a `workspace_deleted` record (no workspace content). Other members keep their accounts but lose the workspace.
- **Account: anonymise.** The user row stays (the audit trail in other workspaces must keep pointing at a valid id; identity rules say history survives) but its email becomes `deleted-<id>@deleted.invalid`, name and password are cleared, it is deactivated and every token is revoked. The person's memberships, private preferences, OAuth handshakes and sign-in records are deleted. Notes they wrote into a workspace stay with the workspace. The original email address becomes free to register again.
- **Sole owners are blocked (409)** until they make someone else an owner or delete the workspace.

## Guards that keep this true
`tests/test_privacy.py::test_every_table_has_an_export_and_a_deletion_decision` fails when a new table is added without (a) an export decision (`EXPORT_COLUMNS`, `HANDLED_BY_HAND` or `EXCLUDED`) and (b) a `workspace_id` column or an entry in `NOT_WORKSPACE_DATA`. It also fails if an export column name looks like a secret.

## Not done
No scheduled or soft-delete grace period (deletion is immediate and irreversible), no email confirmation (there is no mail system yet), no deletion of backups (they age out on their normal cycle), and no separate "export everything for a workspace as files". Postgres has not been exercised here: foreign-key order is verified on SQLite with foreign keys switched on.

## B3 addition
`ai_usage_daily` and `workspace_ai_limits` (migration 0024) are in the workspace export (counts and the cap only) and are erased with the workspace. They hold no personal data and no content. See `docs/AI_USAGE.md`.

## B4 addition
`workspace_subscriptions` (migration 0025) is in the workspace export as status and dates only (no Polar ids) and is erased with the workspace. A workspace with a paid plan cannot be deleted until cancelled. Polar receives the workspace id and the checkout starter's email. See `docs/BILLING.md`.

`password_reset_tokens` (migration 0026) holds only a SHA-256 hash of each emailed reset token with its expiry, never the token. It is not exported (security data) and is deleted with the account. If email is on, your email provider receives the recipient address and the message (a reset link or a notice). See `docs/EMAIL.md`.

`email_verification_tokens` and `users.email_verified_at` (migration 0027): a hash of each one-time confirmation link, the address it was sent to and its expiry; the time an address was confirmed. Tokens are not exported and are deleted with the account.

`workspace_invites` (migration 0028): the invited email address, role, who invited, a token hash and expiry. It is exported without the address or hash and is deleted with the workspace. Approval alert emails (B6c) go to owners and admins and contain only a count and the workspace name; `approvals.alert_sent_at` records when. `usage_alerts` (migration 0030) records only that an allowance email was sent for a workspace and month (no address, no content); it is deleted with the workspace. If you enable error tracking (`SENTRY_DSN`), scrubbed error reports (error type, redacted message, code location, request path; no bodies, headers, users or secrets) go to Sentry: list it as a sub-processor. Allowance and payment emails go to owners/admins through your email provider and contain the workspace name, a percentage or a date. If email is on, your email provider receives the invited address and the message.

## Two-factor data (C16)
If a person turns on two-factor sign-in we store an encrypted authenticator secret, the time step of the last code used, and hashed backup codes. They are used only to check sign-in and are deleted with the account (or when the person turns it off). The data export states only whether two-factor is on.
