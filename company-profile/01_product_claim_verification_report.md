# ACEDEN AI OS — Product-Claim Verification Report (Substep 1)

Method: static inspection of the supplied repository (`aceden-ai-os-C16`, roadmap through C16), its README roadmap, `docs/*`, `docs/ACCEPTANCE.md` and `docs/LAUNCH.md`.
Limits: the original six-page profile was NOT supplied (only the master prompt and the repo), so claims are checked against the repo, not against the old text. The test suite was NOT executed here (dependencies not installed; `docs/LAUNCH.md` gate 1 itself says it was "never run on your environment").

Legend: **VERIFIED-CODE** = implemented and covered by tests in the repo. **UNVERIFIED-LIVE** = cannot be confirmed without a running deployment. **PLANNED** = not in the repo.

## 1. Claims listed in the master prompt

| Claim | Status | Evidence / note |
|---|---|---|
| Six connected systems (Gmail, Google Calendar, HubSpot, Slack, Asana, Aceden) | VERIFIED-CODE (connector code exists for all six). UNVERIFIED-LIVE (never run against real accounts) | `app/connectors/{email/gmail,calendar/google_calendar,crm/hubspot,chat/slack,project/asana,aceden}`; LAUNCH gate 7 "real LLM + real connector" is OPEN; Google app verification not done (REAL_WORLD_CHECKS). Say "six connectors built", not "six live integrations". |
| Automated test count | PARTLY. Static count: 1,809 `def test_` in 133 backend test files (parametrized tests add more) + 41 frontend test files. NOT executed | Use "1,800+ automated tests in the repository" only after you run `pytest` once and confirm it passes. Safer wording: "extensive automated test suite". |
| Five autonomy levels | VERIFIED-CODE | `app/kernel/policy_store.py`: levels 1–5. Default baseline = level 3. Level 4 needs explicit allowlist + execution cap. Level 5 = level 4 + mandatory guardrails (cap, escalation rule, owner-routed high-risk approvals) and "adds no extra authority". |
| AI orchestration / agents | VERIFIED-CODE, but narrow | Goal decomposition into bounded DAG plans, orchestrator, agent runs with budgets. Only **two** starter agents exist, both read-only: Operations Agent, Business Insight Agent (`app/agents/starter.py`). |
| Recurring workflow execution | VERIFIED-CODE. Needs scheduler worker deployed | Workflows + interval and weekday/time schedules with timezone (C8), worker `python -m app.workflows.ticker`. |
| Workspace isolation | VERIFIED-CODE | `docs/ISOLATION.md`, `tests/test_isolation.py`, route sweeps, two-company preflight. |
| Credential encryption | VERIFIED-CODE | AES-256-GCM, rotation, revocation, root-key change (`app/security/crypto.py`, `docs/CREDENTIALS.md`). |
| Two-factor authentication | VERIFIED-CODE, **opt-in** | C16: TOTP (RFC 6238) + 10 single-use backup codes (`app/api/mfa.py`). NOTE `docs/LAUNCH.md` "Known limits" still says "no MFA / no email verification / no password reset" — that text is STALE; fix it. |
| Audit logging | VERIFIED-CODE | Content-free audit events; workspace activity page; date-ranged export up to 5,000 rows (C7). |
| Approval workflows | VERIFIED-CODE | Input-bound approvals, no self/agent approval, expiry, owner-only routing option. |
| Data export and deletion | VERIFIED-CODE | B2, `docs/PRIVACY.md`: user export, anonymised account deletion, owner workspace export / hard delete. |
| Billing and subscriptions (Polar) | VERIFIED-CODE, **off by default**. UNVERIFIED-LIVE | B4: owner-only checkout/portal, signature-verified webhook. Keep "Polar billing" only as "subscription billing via Polar, per workspace"; do not say it is live until you confirm. |
| Free plan | VERIFIED-CODE (as a plan state with a lower monthly AI allowance when billing is on) | `app/billing/plan.py`, `ai_free_monthly_cap_units`. Public availability UNVERIFIED-LIVE. |
| Production readiness | **NOT VERIFIED — do not claim** | `docs/LAUNCH.md` gates 1–10 and 13 are OPEN (suite never run on your env, backup drill, production settings, preflight on a deployed instance, real LLM+connector pass, external security review, load test). Say "built to a launch-gate checklist". |

## 2. Connector reality (what each can actually do)

| System | Read | Write (approval-gated, opt-in `allow_write`) |
|---|---|---|
| Aceden (external) | task list / get (read-only) | — |
| HubSpot (CRM) | leads list / get | `crm.lead.create` |
| Slack | public channels only | `chat.message.post` |
| Asana | one configured workspace | — |
| Gmail | read-only scope | `email.draft`, `email.send` |
| Google Calendar | read | `calendar.meeting.create` |

Not built: accounting, e-commerce, marketing apps, internal databases, custom-software connectors (the connector kit/domain interfaces exist, so these are PLANNED extensions).

## 3. Capability classification for the profile

**AVAILABLE NOW (in code, tested; not yet customer-proven):** independent architecture (no code dependency on Aceden apps); multi-tenant workspaces + roles; encrypted per-workspace credentials; single kernel execution boundary; approvals; policy/autonomy levels 1–5; goal understanding + planning; plans/orchestration; two read-only starter agents; memory/knowledge with provenance; workflows, events, recurring schedules; four read-only business capabilities (operations "attention" digest, qualified sales opportunities, weekly changes, meeting briefing); six connectors; monitoring dashboard + alerts; audit + CSV export; TOTP 2FA; data export/deletion; AI usage caps; Polar billing code (off by default); email (SMTP, off by default); React web app (sign-in, connections, goals/plans, approvals, activity, knowledge, recurring, team, billing, AI rules, monitoring).

**IN DEVELOPMENT (honest status):** real-world validation: running the suite on your environment, PostgreSQL full-run follow-ups, deployment + preflight, real LLM/connector pass, Google OAuth app verification, external security review.

**PLANNED (not in repo):** Sales, Marketing, Customer Management, Executive Intelligence, Administrative and Workflow-Coordination agents (only Operations + Business Insight exist); marketing/SEO/content/campaign workflows; lead discovery; finance/administration capabilities; accounting, e-commerce, marketing and database connectors; alert delivery (alerts are read-only today); push/email notifications of alerts beyond approval emails.

## 4. Must NOT appear in the profile
Customers, revenue, pilots, certifications (SOC 2, ISO, GDPR-compliant), uptime/performance benchmarks, a production deployment, any office/phone/international presence. `docs/ACCEPTANCE.md` criterion 15 (measurable business value) is MANUAL/unproven; acceptance runs use a scripted fake LLM and mock connector.

## 5. Contact information
- Website: acedengroup.com — taken from your own earlier statement, not found in the repo. Please confirm it is the right public URL for this product.
- Email: none in repo (`REACT_APP_SUPPORT_EMAIL` is blank). Provide one, or the profile will show website only.
- Governing law in the legal config is "Pakistan (confirm with lawyer)": not used in the profile.

## 6. Decisions needed from you (small)
1. Confirm website URL, and a contact email if you want one printed.
2. Confirm the profile should say "built and tested; pre-launch" (recommended) rather than implying a live product.
