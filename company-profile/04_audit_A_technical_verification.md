# Final audit — Substep A: technical verification (code, tests, docs)
Legend: CONFIRMED = read in code and a test exists in the repo (tests not executed here). PARTLY = true with a qualifier. MISMATCH = document wording must change. Nothing here was run live.

| # | Area | Verdict | Evidence | Document action (Substep B) |
|---|---|---|---|---|
| 1 | Credential encryption | CONFIRMED | `app/security/crypto.py`: AESGCM, 32-byte key (HMAC-SHA256 derivation from the app secret), random 12-byte nonce, AAD = workspace_id:credential_id, key-id envelope, previous-key rotation | none (AES-256-GCM is accurate). Note: single app secret, no external KMS |
| 2 | Workspace isolation | CONFIRMED | `docs/ISOLATION.md`, `tests/test_isolation.py`, route sweeps; app-layer enforcement (membership from DB, workspace_id filters, FKs), not database row-level security | none; keep "tested", avoid "guaranteed" |
| 3 | Authentication / 2FA | CONFIRMED, opt-in | `app/security/totp.py` (RFC 6238, SHA-1, 6 digits, 30 s, replay-proof), `app/api/mfa.py` (backup codes, password re-check, throttled); `tokens.py` token version revocation; `throttle.py` | none |
| 4 | Email-confirmed sensitive actions | PARTLY | `confirmed_email.py`: enforced only while email can be sent | add "when email is configured" |
| 5 | Memory / knowledge | CONFIRMED | `app/memory/*`: kinds, provenance, freshness, secret rejection, keyword-overlap ranking (not semantic/vector search) | none; do not call it semantic |
| 6 | Goal interpretation and plan DAGs | CONFIRMED (mechanics) | `app/intelligence/*`, `app/orchestration/plan.py` (max 20 steps, cycle check, grants no authority) | qualify: tested with a scripted fake model; real-LLM run not done (`docs/PRODUCTION.md`) |
| 7 | Agent execution | CONFIRMED | `agents/definition.py` rejects platform permission namespaces; step/tool-call/LLM-call budgets and deadlines in `agents/runs.py`; 2 starter agents | none |
| 8 | Workflow scheduling | CONFIRMED | `workflows/calendars.py` (weekdays, local time, IANA timezone), interval schedules, worker + heartbeat. Needs the worker process running | add nothing; wording already ok |
| 9 | Six connectors | CONFIRMED as code; NOT live-validated | Slack public-only, Asana one workspace, Gmail/Calendar scopes, Aceden read-only, HubSpot. `docs/CONNECTORS.md` states HubSpot, Slack, Asana and Google are "Not verified against the real services"; tests use `httpx.MockTransport` | **MISMATCH:** connectors are tagged AVAILABLE. Re-tag IN DEVELOPMENT (live validation) |
| 10 | Live connector / real LLM validation | NOT DONE | `docs/LAUNCH.md` gate 7 OPEN; `docs/PRODUCTION.md` "UNTESTED HERE" | state clearly; add status definitions |
| 11 | Approvals | CONFIRMED | `kernel/approvals.py`: no self-approval by default, agents cannot approve, expiry (TTL), owner-only routing option; `test_c09` bypass test | none |
| 12 | Five autonomy levels | CONFIRMED | `kernel/policy_store.py`: OBSERVE, RECOMMEND, PREPARE (default), EXECUTE_LOW (allowlist + cap), AUTONOMOUS (level 4 + mandatory guardrails; no extra authority) | none on names |
| 13 | "Authority only ever tightens" | **MISMATCH** | Level 4 is "the only level that can loosen anything"; only the extra knobs are tighten-only | change diagram title and the p9 sentence |
| 14 | Audit logging | PARTLY | `kernel/audit.py` redacts secret-named fields only; `tool_executions` stores input/output; "content-free" is true for monitoring, AI-usage and LLM audit events, not for every record. Export: 5,000 rows, up to 366 days, export itself recorded | **MISMATCH:** remove "content-free" for the audit trail; say "secret fields redacted" |
| 15 | Single execution boundary | CONFIRMED | `test_c07`: static scan finds `.handler` used only in `kernel/service.py` | none |
| 16 | Independent core | PARTLY | `test_c01`: core never imports the Aceden connector or provider registry; it may reuse generic connector infrastructure | reword "never imports connector code" to "never imports the Aceden connector or any specific connector" |
| 17 | Personal data export / deletion | CONFIRMED, with limits | `docs/PRIVACY.md`: account is anonymised (not removed), workspace hard-deleted, sole owners blocked, backups not purged | say "account anonymisation" |
| 18 | Backup and recovery | PARTLY | SQLite backup/verify/restore tool exists; PostgreSQL uses standard pg_dump (tested procedure listed as to-do); drill (LAUNCH gate 3) OPEN | qualify: tooling exists, recovery drill pending |
| 19 | Usage limits | CONFIRMED | `docs/AI_USAGE.md`: counts only, platform and workspace caps checked before calls | none |
| 20 | Operational monitoring | PARTLY | summary, health, latency, alerts, dashboard exist; alerts are read-only, not delivered anywhere | say "viewed on the dashboard; no alert delivery" |
| 21 | "Everything above is tested" (p9) | MISMATCH | backup drill, live services, external review open | rewrite closing line of p9 |
| 22 | Production / customers / certifications | NOT CLAIMED | none appear in the document | none |

## Status model to apply in Substep B
AVAILABLE NOW = implemented in the platform and covered by automated tests (governance, isolation, encryption, authentication, approvals, plans, memory, workflows, monitoring, data rights).
IN DEVELOPMENT = built, but validation is still ongoing: all six connectors and every feature that reads or writes through them (attention digest, opportunities, weekly changes, meeting briefings, email/calendar/CRM/chat writes), and AI interpretation and planning with a real model.
PLANNED = not in the code (other six agents, marketing/finance capabilities, more connectors, alert delivery, independent security review).
