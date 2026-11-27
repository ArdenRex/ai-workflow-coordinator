# Final audit — Substep B: corrections applied
Status model now used everywhere (key printed on page 4): AVAILABLE NOW = implemented in the platform and covered by automated tests · IN DEVELOPMENT = built, validation still under way · PLANNED = not in the product today.

| Finding (see 04) | Correction |
|---|---|
| Connectors tagged AVAILABLE | All six now IN DEVELOPMENT in the integrations diagram, connector table, architecture layer 5 and page 7 note: "tested against mock systems only; none validated against a live service" |
| Features that run through connectors | Attention digest, opportunity ranking, weekly changes, meeting prep, follow-up/communication drafts re-tagged IN DEVELOPMENT (page 6). Recurring workflows stay AVAILABLE NOW (platform feature) |
| Starter agents | Tagged IN DEVELOPMENT (implemented; tested with mocks and a scripted model). Six other agents PLANNED |
| Real AI model never exercised | Stated on pages 4, 5, 12 |
| "Authority only ever tightens" | Replaced by "Explicit, bounded, owner-controlled"; page 9 sentence now says autonomy above level 3 needs explicit allowlists and caps |
| "Content-free audit trail" | Removed; now "secret-like fields redacted, exportable by date range" |
| Email-confirmed actions | "when email is configured" |
| Account deletion | "account anonymisation" |
| Backup | "SQLite backup/restore tool, documented PostgreSQL procedure, recovery drill still to be run" |
| Alerts | "not yet delivered by email" |
| Isolation wording | "enforced in the application and verified by cross-company tests" |
| Independent core | "imports no specific connector, not even Aceden's" |
| Page 9 "all tested" line | "Implemented and covered by automated tests, except where noted" |
| Page 12 status | Built and tested against mock systems and a scripted AI model; live validation, deployment checks and security review still to come; "extensively" removed |
| Repo doc | `docs/LAUNCH.md` stale "no MFA / no email verification" line corrected |
| Layout | Architecture diagram bottom padding cropped; spacing rebalanced so every page ends above the footer (page 9 is tightest) |
Note: `02_page_copy.md` is the earlier copy deck; the PDF and `source/build.py` are authoritative.
