# Change report: original six-page profile -> 12-page company profile
(The original six-page file was not supplied; changes are described against the master prompt's brief.)
- Expanded to 12 pages with one purpose each: cover, about, problem/approach, architecture, agents, capabilities, integrations, how it works, security, industries, value, Aceden Group and future.
- Added five custom SVG diagrams (diagrams/): architecture, agent ecosystem, integrations, execution loop, autonomy levels.
- Every capability is tagged AVAILABLE / PLANNED / IN DEVELOPMENT based on the verification report.
- Claims deliberately softened: "six connectors built" (not live integrations); two read-only starter agents (not eight); no production-readiness, customer, certification, benchmark or savings claims; test count not quoted until pytest is run on your environment.
- Preserved: dark charcoal + coral identity, philosophy line, five autonomy levels, controlled execution loop.
- Contact: acedengroup.com only; no email, address or phone.
- Source: source/build.py generates profile.html; PDF is printed from it with Chromium.
- Still to do by you: run pytest once (then you may quote a test count); confirm website; update stale "no MFA" note in docs/LAUNCH.md.

## Round 2 polish
- Added a consistent line-icon set (stroke icons on card titles throughout).
- Diagram text enlarged (about 7-8pt on paper at full page width); long footnotes moved out of the SVGs.
- PNG copies of all diagrams at 2x in diagrams/png/.
