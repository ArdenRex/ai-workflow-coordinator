# ACEDEN AI OS Company Profile 2026 — Final audit report

## 1. What was verified
Read in the repository (code, tests, docs) and compared with the profile: AES-256-GCM credential encryption (workspace-bound AAD, key rotation); workspace isolation design and test suite; sign-in throttling, token revocation and opt-in TOTP two-factor with backup codes; memory/knowledge store; goal understanding and plan DAGs (max 20 steps, cycle checks); agent scoping and budgets; workflow scheduling (weekday/time/timezone); the six connectors and their scopes; approvals (no self- or agent-approval, expiry, owner routing); five autonomy levels; audit redaction and export; personal-data export/deletion; backup tooling; AI usage caps; operational monitoring. Details: `04_audit_A_technical_verification.md`.
Visual: all 12 pages rendered and inspected; automated checks for overflow, clipping, page-edge collisions and embedded fonts (Inter embedded; PDF 12 pages, A4).

## 2. What was corrected
See `05_audit_B_corrections.md`. Main items: all six connectors, the two starter agents and connector-dependent capabilities re-tagged IN DEVELOPMENT; status key added (page 4); "authority only ever tightens" and "content-free audit trail" removed as inaccurate; qualifiers added for email-confirmed actions, account anonymisation, SQLite-only backup tooling, undelivered alerts, application-level isolation; page 12 status stated plainly. Visual pass: connector/capability tags aligned in a consistent right-hand column, autonomy diagram enlarged and re-centred, whitespace rebalanced on pages 3 and 6, architecture diagram padding trimmed. Stale MFA note in `docs/LAUNCH.md` fixed.

## 3. What remains unverified
- The automated test suite was never executed in this review (the profile quotes no test count).
- No connector has been exercised against a live service (HubSpot, Slack, Asana, Google, Aceden); no real AI model run.
- No deployed instance, PostgreSQL full run, backup/restore drill, load test or external security review; Google OAuth app verification not done.
- Polar billing and the free plan are not mentioned in the profile because live status is unconfirmed.
- Contact details: only `acedengroup.com`; confirm it is the correct public address.
- Minor: diagram text is 6-8pt on paper (legible, small); page 9 is dense.

## 4. Ready for external presentation?
Yes, as an honest "built and tested, pre-launch" introduction for partners, advisers and early investor conversations: it makes no claims of customers, certifications, benchmarks or live production use, and every capability is tagged by status. Before wider enterprise distribution: run the test suite, complete live connector and real-model validation, and replace the IN DEVELOPMENT tags as each is proven, then regenerate the PDF with `source/build.py`.
