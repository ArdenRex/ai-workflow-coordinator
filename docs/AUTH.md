# Authentication (Step 4.2)

- `POST /auth/register` -> creates a user (no workspace yet; workspaces arrive in 4.3). 409 on duplicate email (case-insensitive).
- `POST /auth/login` -> `{access_token, token_type: bearer, expires_in}`. One identical 401 for unknown email, wrong password, disabled account; unknown emails still burn a hash verify to equalize timing.
- `GET /auth/me` -> current user. `get_current_user` (app/api/deps.py) is the only way endpoints learn the caller; it re-checks the user exists and is active on every request.
- Passwords: stdlib scrypt, embedded params, auto-rehash on login if params change. Policy: 10-128 chars, not blank.
- Tokens: HS256 JWT, algorithm pinned, requires exp/iat/sub/iss, typ=access. Signing key = HMAC(APP_SECRET_KEY, "aceden-ai-os:jwt") so the root secret is never used directly (4.4 will derive a separate encryption key).
- Config: `ACCESS_TOKEN_TTL_MINUTES` (1-1440, default 60), `REMEMBER_ME_TTL_DAYS` (1-90, default 30; used when login or password change sends `remember_me: true`), `JWT_ISSUER`.

Known gaps, scheduled later: login/register rate limiting (Step 14), refresh tokens / token revocation and password change/reset (not in roadmap yet; decide after 4.6), email verification.

## Confirmed email for sensitive actions (C12)

Signing in is never blocked by an unconfirmed address. What an unconfirmed address cannot do, **while email can be sent**:

| Blocked until confirmed | |
|---|---|
| Team | add, remove or change a member; send or revoke an invitation |
| Connections | add, remove or rotate a credential (this includes AI provider keys); start an OAuth connection |
| Approvals | approve or reject an AI action |
| Rules and limits | change AI rules (policy) or the AI usage limit |
| Billing | open checkout or the billing portal |

The answer is `403` with "Please confirm your email address first. Open Account and press Send confirmation email."

**Never blocked:** sign-in, every read, running the AI, creating a workspace, downloading or deleting your own data, deleting a workspace you own, and removing yourself from a workspace.

**Only while email works:** if email is off or `FRONTEND_URL` is unset, nobody could ever confirm, so nothing is enforced. `REQUIRE_CONFIRMED_EMAIL=false` turns it off even then.

**Rollout:** accounts made before B6a are unconfirmed. The first time one of them tries a blocked action after you switch email on, it is refused until they press "Send confirmation email" on the Account page. The app shows a banner with a "Confirm now" button on every page except Account (driven by `email_confirmation_required` on `GET /auth/me`). Tell existing users before switching email on.

**Adding a route:** `tests/test_c12_confirmed_email.py` lists every mutating workspace route as gated or deliberately not gated and fails until a new route is placed in one list. The gated list is `GATED` in `app/security/confirmed_email.py`.

**Not covered:** accepting an invitation already requires a confirmed address (B6b). An unconfirmed person can still run AI work and use up the allowance; that is limited by plan and the per-workspace limits, not by this switch.

## Two-factor sign-in (C16)

**Opt-in per person**, with any authenticator app (Google Authenticator, Microsoft Authenticator, 1Password, Authy and so on). Standard TOTP: 6 digits, 30-second steps, HMAC-SHA1, one step of clock drift allowed (checked against the RFC 6238 test vectors). No new dependency.

**Turning it on** (Account page, or the API): `POST /auth/mfa/setup` with the current password returns the key (and an `otpauth://` link); the person adds it to the app and proves a first code with `POST /auth/mfa/enable`, which switches it on and returns **10 backup codes, shown once**. Nothing changes for sign-in until that first code is proven. A notice email goes to the account's address.

**Signing in with it on:** `POST /auth/login` with the right password returns `{"mfa_required": true, "mfa_token": ...}` and **no session**. The challenge token is a different token type that is never accepted as a session, lives `MFA_CHALLENGE_TTL_MINUTES` (default 5) and dies if the person's sessions are revoked meanwhile. `POST /auth/login/mfa` with the token and a code (app code or backup code) returns the normal session. "Remember me" carries through.

**Rules that matter**
- A code works **once**: the used 30-second step is recorded and claimed with one conditional UPDATE; a backup code is claimed the same way. Backup codes are single-use, case and dash insensitive.
- **Password required** to start setup, to turn it off, and to make new backup codes (the last two also need a code). So someone holding a stolen session cannot lock the owner out of their own account or quietly remove the protection.
- **Guessing is throttled** with the sign-in throttle under a per-person key (`AUTH_MAX_FAILED_LOGINS` failures, then 429). While locked, even the right code is refused. With `REDIS_URL` set the lock holds across servers.
- The secret is stored **AES-256-GCM encrypted**, bound to its owner's id (a copy in another row will not decrypt); backup codes are stored only as keyed hashes. Neither appears in an audit entry, a log, an email or the data export (the export says only `two_factor_enabled`).
- A wrong code on a route that needs a session answers **400**, not 401, because the app treats any 401 there as "your session ended". The public second sign-in step answers 401.
- A password change or reset does **not** switch it off.
- Deleting your account removes the secret and codes. Deleting an account needs only the password (never a code), so losing the phone cannot block a privacy right.

**Lost phone and lost backup codes (operator recovery):** after you have checked who is asking, run on the server
`python -m app.auth_admin reset-mfa person@example.com`. It turns two-factor off for that one account, deletes the secret and codes, signs the account out everywhere and writes an `mfa_reset_by_operator` entry. Their password is untouched, so they sign in and can set it up again. The command prints fixed text only.

**Audit entries** (in the person's own activity): `mfa_enabled`, `mfa_disabled`, `mfa_codes_renewed`, `login_mfa_required`, `mfa_failed`, `mfa_password_failed`, `mfa_backup_used`, `mfa_reset_by_operator`.

**Not built:** a QR code (the key is shown for typing, with an `otpauth://` link for phones), requiring two-factor for admins or for a whole workspace, hardware security keys and passkeys, and SMS codes (deliberately: SIM-swap risk).

**Tell your users:** a 403 now shows its own sentence for "Current password is incorrect" and the confirm-your-email hint (C12), instead of the generic role message.
