# Control effectiveness evidence report

Named editors, publishers and auditors can request
`GET /v1/control-effectiveness?freshness_days=90` (1–366 UTC calendar days,
including today). The response is a read-only JSON report using existing
tenant-scoped append-only control checks. No schema migration is needed.

Every catalogue control is represented. Failure takes precedence over
inconclusive evidence, which takes precedence over recorded passes.
A control without recent observations is stale if older evidence exists;
otherwise it has no evidence. Future-dated records are excluded and counted.
The pass rate is passes divided by all in-window observations, including
inconclusive results; a zero denominator produces null, not 100%.

These are recorded reviewer outcomes, not independent automated execution of
controls. Catalogue coverage is not applicability coverage. No external
evidence is fetched or verified, no risk score is changed, and no regulatory
compliance conclusion follows. Use the report to prioritise reviewer follow-up.
The existing control register remains the evidence source.

Example: two passes, one failure and one inconclusive result produce a 50%
observed pass rate and a failure-observed status. A later pass does not erase
another failure within the window.

Rollback before merge: close this pull request. After merge: revert its commits
through an approved pull request. Existing evidence remains unchanged.

## Workspace and gateway evidence

Open Governance registers as a named editor, publisher or auditor. Choose the evidence window, refresh the report, review colour-coded outcomes and suggested follow-up, and download the displayed JSON snapshot. Colours describe evidence outcomes, not regulatory compliance.

Gateway verification counts use distinct check IDs with expectations recorded during the selected UTC window. Any mismatch for a check takes precedence over matches. These counts are separate from catalogue control checks and do not establish current deployment effectiveness or external enforcement. No new runtime tests or external requests are executed by this report.
