# Changelog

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
- Add workspace pages for the classifier, system register, framework library
  and document generator.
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
