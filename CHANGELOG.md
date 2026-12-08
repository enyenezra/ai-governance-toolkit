# Changelog

## Unreleased governance reporting

- Add a control effectiveness report with evidence freshness, gateway verification totals, and JSON export. The React panel loads independently of Governance Registers.

## Unreleased security review

- Close oversized-body 413 responses with `Connection: close` so an undrained
  stream cannot stall a keep-alive connection.
- Resolve outbound webhook and audit-sink hosts and reject loopback, link-local,
  private and other non-public addresses before connecting; operators can allow
  internal collectors through `AIGOVKIT_OUTBOUND_PRIVATE_HOSTS`.
- Cap Markdown, JSON, CSV and DOCX exports at the same 25,000-character and
  1,200-line bounds as PDF, returning 422 before rendering or auditing.
- Fail bootstrap with a parser error when `AIGOVKIT_DATABASE_URL` is unset
  instead of raising a `KeyError`.
- Attribute seeded sample systems and assessments to `sample-seed`, mark both
  documents `sample`, and audit every seed write with an in-app outbox event.
- Attribute JSON inventory imports to `json-import` so each upsert writes an
  `inventory.upserted` audit event instead of passing through unaudited.
- Require `--tenant` before seeding sample AI systems when tenants are
  configured, so one bootstrap run cannot fan sample data across every schema.
- Reject HTTP request bodies over 1 MiB before routing or authentication,
  including streamed bodies that omit `Content-Length`.
- Record bootstrap import and seed audit events with the `bootstrap` credential
  instead of claiming an API key was used.
- Cap every PDF renderer, including document templates, published policies and
  executive reports, at 25,000 characters or 1,200 lines. Larger documents
  return 422 before ReportLab lays them out; document-template exports also skip
  their audit event.
- Render Markdown bold, italic and horizontal rules in PDF exports, keep
  submitted entities as literal text, and set the PDF title metadata.
- Document the export aliases' method and schema behaviour, the PDF size cap and
  that WinAnsi-unsupported glyphs render invisibly rather than being dropped.

## Unreleased AI Act assessment layer

- Add a deterministic EU AI Act and NIST-aligned use-case classifier with a
  pinned ruleset version. Rules and the weighted score each propose a tier and
  the higher tier is reported, so a transparency duty no longer lowers a
  high-risk result.
- Add a curated framework library of seven cited documents, filterable by
  jurisdiction, document type, risk category and text.
- Add an AI system register that saves each use case with its assessment, tier,
  score and status. Status changes require a justification and the current
  `expected_updated_at`, and the update is a single conditional statement so a
  concurrent write fails with 409 instead of bypassing the approval guard;
  blocked or unacceptable systems cannot be approved.
- Add an audit-export prefix for guardrail, risk-report, profile and policy
  actions so those audit classes are delivered with the rest.
- Add Markdown exports for an acceptable-use policy, vendor questionnaire and
  model card.
- Add PDF exports: `POST /v1/exports/{template_id}` accepts
  `format: "markdown" | "pdf"`, renders the generated Markdown with ReportLab
  and returns an attachment with `nosniff`; both formats record one
  `export.generated` audit event and no submitted values.
- Add short workspace aliases (`/frameworks`, `/inventory`, `/assess`,
  `/templates`) that 307-redirect to the matching workspace tab.
- Add an opt-in `--seed-ai-systems` bootstrap flag that inserts three sample AI
  systems spanning the minimal, limited and high tiers, skips existing
  documents and prints the inserted count.
- Add workspace pages for the classifier, system register, framework library
  and document generator.
- Turn the use-case intake into a three-step wizard with per-step validation.
  The register adds a kind filter plus vendor/model and sensitivity columns and
  shows the unacceptable tier as "Critical".
- Add a Markdown/PDF format selector to the document generator and run the
  stub-API workspace harness in CI.
- Save the system and its assessment in one transaction, record system,
  assessment and export actions in the audit log, and keep governance API
  responses out of caches and content sniffing.

## Unreleased governance expansion

- Add browser SSO, managed membership, access requests and recertification.
- Add published policy exports, redlines, review schedules and acknowledgement coverage.
- Add runtime gate deployment, rollback, suspension and decision verification.
- Add provider metadata discovery, adaptive readiness and operational registers.

## Unreleased identity and audit

- Validate RFC 9068 access tokens against a trusted local public JWKS.
- Bind verified subjects to named tenant roles and record attributable governance writes.
- Provide a restricted audit API and workspace view.

## Unreleased policy publication

- Added an independent publisher role and a version-specific published policy view.
- Added named-member acknowledgement receipts tied to the exact publication.

## Unreleased policy review

- Named tenant editor and reviewer keys with independent decisions.
- Immutable clause revisions, submission and review events in the policy library.

## Unreleased foundation

- Tenant-scoped reader and editor sessions, organisation profiles and schema isolation.
- Readiness assessments with versioned scoring and ranked remediation tasks.
- Twelve deterministic policy templates, a proposed control catalogue and saved drafts.
- Governance workspace with live inventory, assessment reports and policy views.
- Existing risk demo, simulations, imports and PostgreSQL permission checks remain accessible.

## Unreleased reporting and operations

- Added executive trend filters, policy reminders, incident intake and training courses.
- Added policy-linked rule bundles, fail-closed ASGI enforcement and Entra group sync.
- Added signed audit pages, offline verification and operator-gated audit retention.

## Unreleased connected discovery

- Added Microsoft 365 and Google Workspace app and managed-device discovery.
- Added passive network device reconciliation and approved DNS or proxy signals.
- Added provider previews, scheduled sync, and Connected discovery and Devices views.

## Pilot-readiness preview

- Added connector coverage, latest attempt state, evidence and local disconnect controls.
- Added repeatable Compose demo, backup and restore guidance, and a pilot checklist.
- Added browser accessibility and permissions to CI and tested an adapter against the database-backed gate.

## Unreleased notifications

- Added a transactional outbox, in-app notices, SMTP and signed HTTP delivery.
- Added scheduler dispatch, retry backoff, dead-letter status and attempt history.
