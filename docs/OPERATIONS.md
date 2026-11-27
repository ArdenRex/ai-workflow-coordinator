# Operations: error tracking and the scheduler watchdog (C4)

## Error tracking (Sentry, optional)
- Set `SENTRY_DSN` (the https DSN of a Sentry project) on the **API and the worker**. Unset = off. Install is already in `requirements.txt` (`sentry-sdk`).
- What leaves the server: the error type, a redacted message, the stack (file, function, line number), the request method and **path only**, the release, the environment and a `component` tag (`api` or `worker`).
- What never leaves: request bodies, headers, cookies, query strings, users, IP addresses, local variables, source lines, breadcrumbs, extra data, host name, performance traces. The event is rebuilt from an allow-list, so a field the SDK adds later is dropped too. Messages have emails, bearer tokens, JWTs, `password=`/`token=`/`key=` values, query strings and long token-like strings replaced.
- A DSN set without the package installed stops startup with a clear message. A Sentry problem at runtime is logged and never affects the app.
- Still your call: Sentry is a processor of this data. Add it to the Privacy Policy sub-processor list before turning it on for real customers, and pick an EU/US region to match.

## Scheduler watchdog
The worker cannot report its own death, so something else must check. Two options, use either or both:
1. **Uptime monitor** (UptimeRobot, Better Stack, etc.): watch `GET https://<api>/health/worker`. It answers `200 {"status":"running"}` while the heartbeat is fresh, else `503` with `stale` or `never`. No data beyond that one word.
2. **Watchdog command** from any cron or scheduled job that is not the worker: `python -m app.workflows.watchdog` (every 5 minutes is plenty). Exit code `0` = running, `1` = stale, never reported, or unknown. With `OPERATOR_ALERT_EMAIL` and email set up it also writes to you: once when the worker goes down, a reminder every `WATCHDOG_REPEAT_MINUTES` while it stays down, and once when it recovers. The email holds only the state and the last heartbeat time.
- "Stale" means no heartbeat for three of the worker's own intervals (the same rule as the workspace scheduler status).
- The open outage is remembered in `operator_alerts` (migration 0031); it holds no customer data.

## Per-workspace request limits (C5)
- Every `/workspaces/{id}/...` request is counted for its workspace in a sliding one-minute window, in two groups: **reads** (GET/HEAD/OPTIONS, `WORKSPACE_MAX_READS_PER_MINUTE`, default 600) and **writes** (everything else, including every request that starts AI work, `WORKSPACE_MAX_WRITES_PER_MINUTE`, default 120). All members of a workspace share the allowance; other workspaces are unaffected. **C13:** inside that, each person also has their own window (`PERSON_MAX_READS_PER_MINUTE`, default 300, and `PERSON_MAX_WRITES_PER_MINUTE`, default 60), counted per workspace. The person's window is checked first, so a member who floods only slows themselves: their refused requests are not counted against the workspace. The two refusals use different sentences ("You are sending requests too fast" vs "This workspace is sending requests too fast"), so it is clear whose limit was hit. Set the person limits at or below the workspace limits; a person limit above the workspace limit has no effect. Same caveats as C5: counters live in each API process, the defaults are starting numbers and not measured, production refuses 0.
- Over the limit: `429` with a `Retry-After` header and the plain sentence "This workspace is sending requests too fast. Please wait a moment and try again." The app's existing 429 handling shows it. The server logs a warning with the workspace id.
- Only signed-in **members** are counted: a signed-out caller or an outsider who guesses a workspace id gets 401/404 first and cannot use up anyone's allowance. Requests outside a workspace (sign-in, account) have their own limits. The scheduler worker does not go through HTTP and is not limited by this.
- `0` means unlimited (development only: production refuses it). Raise the numbers if a legitimate integration needs more.
- **Several API processes (C14):** set `REDIS_URL` (see "Shared counters" below) and the limits are exact across all of them. Without it, the next point applies.
- **Limit of the design:** like the sign-in throttle, the counters live in each API process. With several API workers or hosts each has its own counters, so the effective limit is multiplied by their number. One API process (the usual first deployment) is exact. A shared store (Redis or the database) would be needed for exact limits across hosts.
- This is separate from the monthly AI allowance (B3), which caps total use, and from the connector limit, which caps outbound calls.

## Onboarding checklist (C6)

`GET /workspaces/{id}/onboarding` returns four booleans (`has_system`, `has_rule`, `has_goal`, `has_teammate`) and nothing else: no names, counts or addresses.
Each answer is `null` for a role that could not already read that area (system: `connection:read`, rule: `policy:read`, goal: `agent:run`, teammate: `member:manage`),
and the Home card skips a step it cannot know about. A pending, unexpired invitation counts as a teammate; an expired or revoked one does not.
The card's "Hide this" choice is stored only in the browser (per workspace). No migration, no new setting.

## Audit export by date (C7)

`POST /workspaces/{id}/activity/export` (needs `audit:read`) takes optional `start` and `end` (UTC days, both inclusive) and an optional `event_type`.
It returns the same fixed fields as the Activity list (codes and ids, never content), newest first, up to 5000 rows. `truncated: true` means more matched:
narrow the dates to get the rest. A range of 366 days or more is refused (422). No migration.
Every export writes an `audit.exported` event with the actor, the row count, the dates and whether a filter was used; no addresses, names or content.
The Activity page offers From/To date pickers next to "Download as CSV" and names the file after the range.

## Shared counters with Redis (C14)

By default every API process counts requests for itself, so with N processes or hosts the effective limits are N times higher and a sign-in lockout only applies on the process that saw the failures. Set `REDIS_URL` to share the counters:

- **What is shared:** the per-workspace limits (C5), the per-person limits (C13) and the sign-in throttle (failed-login lockouts and the per-address request limit). **Not shared, on purpose:** the connector call limiter (it protects a customer's own system from one runaway agent, per connection).
- **Setup:** add any Redis (Railway's Redis add-on is enough), set `REDIS_URL=redis://...` (or `rediss://` for TLS) on **every** API process, and redeploy. Logs show "Request limits and the sign-in throttle use a shared Redis store" at startup. Nothing needs a migration. Use a Redis that is not shared with data you care about: the keys are disposable.
- **How it works:** one sorted set per counter holds recent request times; a small script runs atomically inside Redis so two hosts can never both take the last slot. Time comes from Redis, so hosts with different clocks still agree. Keys are a keyed hash of the workspace, person, email or address (no email or address is stored in Redis) and expire after their window, so memory stays small.
- **If Redis is unreachable:** the app keeps running. Each process falls back to its own counters (the old behaviour) and tries Redis again after 15 seconds, so an outage costs one slow request (at most `REDIS_TIMEOUT_SECONDS`, default 0.25 s), not one per request. Logs say "shared rate-limit store unavailable" with the error class only. While it is down, limits are per process again.
- **If the `redis` package is missing** while `REDIS_URL` is set, the app refuses to start with a clear message. A malformed URL is refused at startup.
- **Cost:** two Redis round trips per workspace request (person and workspace) and one per sign-in request. Redis restarts forget the counters, which only gives everyone a fresh minute.
- **Check it:** `redis-cli --scan --pattern 'aios:rl:*' | head` shows keys; they look like random hex.
- **Tests:** `tests/test_c14_shared_limits.py` runs against a real Redis when `TEST_REDIS_URL` is set (a throwaway server such as `redis://localhost:6379/1`; the tests flush that database) and skips those tests otherwise.
