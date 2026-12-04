# Architecture

AIGovKit is a FastAPI process with a PostgreSQL database. The versioned REST API authenticates requests and resolves a server-side
organisation schema before loading records. See [the foundation plan](foundation-plan.md). The original scoring demo is stateless and independent.

## Data and flow

1. An operator records AI tools, agents and their parent tools, assets with an
   explicit classification, role needs, and declared agent-to-asset connections.
2. A role need specifies an exact tool, asset and action. A connection specifies
   an exact agent, asset and one or more actions. Neither is proof of real access.
3. A simulation reads one inventory snapshot and passes it to a pure policy
   function. The connection scan applies that same function to each declared
   action for the supplied role. The API returns reasons and controls.
4. A human reviews recommendations and handles any decision separately.

PostgreSQL stores typed Pydantic records as JSONB under the composite key
`(kind, id)`. A single read provides a consistent snapshot per request. Writes
use parameterised SQL and atomic upserts. The bootstrap command sets up the
initial schema and can import a validated JSON file transactionally. References
may arrive out of order. A missing reference always produces a denied simulation.

## Policy 1.0.0

An exact role need and a declared connection are both required. Unknown agents,
parent tools, assets or access needs produce a deny recommendation. Restricted
assets and administrative or destructive actions also produce deny
recommendations. Otherwise confidential access and writes are medium risk.
Reads of public or internal assets are low risk. The favourable outcome is
`consider_after_review`. All outcomes carry a human approval requirement.

## Policy 1.1.0

This version also requires a registered department, an exact purpose shared by
the agent and its tool, a declared owner on both records, and a role need
matching department, purpose and scope. Older records still load. A role need
without department and purpose can only justify a legacy 1.0.0 simulation.
Use 1.1.0 for new governance workflows. Capabilities are declared metadata.

## Classification and reports

Classification rules use structured flags. Credentials or regulated sensitive
data take precedence, followed by personal data or confidential business data.
Otherwise a declared public release leads to a public suggestion and the
default is internal. Suggestions serve human review and leave inventory unchanged.

Identical validated inventory and inputs yield the same assessment regardless
of input order. A report stores its request and computed decision, policy version,
score, scoring version and timestamp. Reports remain stable as inventory changes
and have no update endpoint. They do not preserve an inventory snapshot or prove
that approval happened. The scoring rubric maps low, medium and high risks to
25, 50 and 100. These values are ordinal indicators.

## EU AI Act assessment layer

`aigovkit/risk_engine.py` is a pure, deterministic classifier. It maps validated
use-case answers to an EU AI Act tier and a 0-100 exposure score and returns a
frozen result with the factor breakdown, rationale, assumptions and an action
list drawn from a fixed catalogue. `RULESET_VERSION` is `1.0.0` and is stored
with every assessment; changing a rule, weight or threshold requires a new
version. Seven weighted factors produce the score: domain 20, autonomy 15,
oversight 15, data sensitivity 15, affected persons 15, reach 10 and vendor
control 10. Impact and likelihood are reported as separate 1-5 heat axes for
prioritisation. Score thresholds are 65 for high and 35 for limited risk.

Rules and the score each propose a tier, and the higher tier wins. A prohibited
practice indicator yields unacceptable risk; an Annex III domain, clinical PHI,
automated decisions without meaningful oversight, or sensitive data beyond pilot
scale yields high risk; interaction with people or synthetic content adds a
transparency duty at limited risk. Because the maximum decides, a transparency
duty cannot lower a high-risk or high-scoring system. The recommended status
follows the tier: `blocked`, `action_required` or `in_review`.

`aigovkit/framework_library.py` serves seven curated documents: the EU AI Act,
NIST AI RMF 1.0, the NIST Generative AI Profile, the OWASP LLM Top 10, ISO/IEC
42001, US Executive Order 14110 (marked rescinded) and UK ICO guidance. The
list endpoint accepts `jurisdiction`, `doc_type`, `risk_category` and `q`
filters and returns summaries with requirement and checklist counts.
`GET /v1/framework-library/{slug}` returns the requirements, the checklist with
evidence hints, the source URL and any note. Every entry is paraphrase plus
citation, not legal advice. Obligations under the EU AI Act apply in stages, so
confirm which ones are in force and the timeline that applies to a system. The
rescinded Executive Order is retained for reference only. ISO/IEC 42001 is
described from its public overview because the standard text is paywalled.

`aigovkit/systems.py` owns the register. `POST /v1/systems/assessments` runs the
classifier and writes an `ai_system` document and an `ai_assessment` document
through `Store.put_documents`, which commits both rows and the
`ai_assessment.created` and `ai_system.created` audit events in one transaction,
so a failure leaves no orphan record. The assessment stores the answers, the
result, the ruleset version, the linked system ID and `created_by` for named
members. `GET /v1/systems` lists the newest records first and filters on status,
risk tier, kind, department and free text with offset and limit pagination.
`GET /v1/systems/summary` counts tiers and statuses, averages the score and
reports the number of high or unacceptable systems. `GET /v1/systems/{id}` and
`GET /v1/systems/{id}/assessment` read one record at a time.

`PATCH /v1/systems/{id}` updates status, owner, department, description or
vendor model. A status change requires a justification of at least five
characters and the current `updated_at` as `expected_updated_at`, which is
rejected with 422 when missing, and appends a bounded status history entry with
the previous status, new status, time, actor member, credential and
justification. The status history keeps the newest 50 transitions; older entries
are dropped from the endpoint, while the audit log records that a change occurred
without its from/to values. When `expected_updated_at` is supplied it must match
the stored `updated_at` or the request fails with 409. The write
itself is a conditional update (`Store.update_document`) that compares
`updated_at` and replaces the body in one transaction, so a concurrent writer
that commits after the read makes this request fail with 409 instead of
bypassing the approval guard, and a losing request records no audit event. An
approval is refused with 409 while the system is blocked or its tier is
unacceptable. The audit action is `ai_system.status_changed` for a status change
and `ai_system.updated` otherwise; both are visible in the restricted audit
view.

`aigovkit/exports.py` provides `GET /v1/export-templates` and
`POST /v1/exports/{template_id}` for an acceptable-use policy, vendor
questionnaire and model card. Export rejects unknown or missing required fields,
escapes markup and returns Markdown with a suggested filename. The optional
`format` field is `markdown` by default or `pdf`; the PDF is rendered with
ReportLab from the same Markdown and returned as an attachment named after the
Markdown file, with `X-Content-Type-Options: nosniff`. Both formats record one
`export.generated` event against the template and never store the submitted
values; a rejected or failed render records nothing.

The workspace shell is served at `/workspace`. `GET /frameworks`, `/inventory`,
`/assess` and `/templates` are 307 redirects to the matching workspace tab
(`#framework-library`, `#systems`, `#assess-ai`, `#documents`) and are excluded
from the OpenAPI schema; only GET is served, so a write method returns 405.

`aigovkit/seed_systems.py` holds three sample use cases for demos: an internal
code helper (minimal), a customer support assistant (limited) and a CV screening
assistant (high). Each pair is classified by `assess_use_case` at seed time and
written with fixed identifiers and the same document shape and audit actions as
the register API. Every seeded document also carries `sample: true` and
`created_by: "sample-seed"`, and the seeder runs with that actor, so each pair
produces attributable audit events. Seeding runs only for
`python -m aigovkit.bootstrap --seed-ai-systems`, is executed per selected
schema, skips a pair whose system or assessment already exists and prints the
number of systems inserted. When tenants are configured the flag requires
`--tenant`: an unqualified run fails instead of spreading sample data across
every tenant schema.

Every route depends on `authenticate`. Readers may list and read; writes require
an editor credential and a reader key receives 403. In single-organisation mode
`AIGOVKIT_API_KEY` acts as an editor. Responses under `/v1/` carry
`Cache-Control: no-store` and `X-Content-Type-Options: nosniff`, and the
workspace pages carry the browser content security policy. HTTP request bodies
are capped at 1 MiB before routing and authentication. An oversized
`Content-Length` is rejected immediately, and streamed bodies without that
header are counted as they arrive; both return 413 with `Connection: close`.
Bootstrap imports and seeds record the `bootstrap` credential rather than
claiming an API key was used, and a run without `AIGOVKIT_DATABASE_URL` exits
with a parser error instead of an unhandled `KeyError`.

Current limits: `GET /v1/systems` returns the newest 50 records unless a limit
is supplied. The answers include a geography, but the classifier always reports
an EU AI Act tier, so a US or UK answer does not switch regime. Assessment
creation has no idempotency key, so a retried request creates another system and
assessment; the workspace form resets after a successful save. Assessment free
text may contain personal or sensitive data and has no automated retention or
redaction policy. Status changes are audited but not role-separated: the same
editor can move a blocked high-risk system back to review and then approve it.
PDF exports use ReportLab's built-in Helvetica, which covers Latin-1/WinAnsi but
has no glyph for characters outside it (for example CJK); those characters are
not printed and leave blank gaps rather than being removed, so the Markdown
export preserves them. Every export format — Markdown, PDF, JSON, CSV and
DOCX — is capped at 25,000 characters or 1,200 lines of rendered source text,
and a larger document is rejected with 422 before any renderer lays it out.
Document-template exports also skip the `export.generated` audit event.

Outbound webhook and native audit deliveries resolve the configured host and
reject non-public addresses (loopback, link-local, private, reserved) before
opening a client, so a misconfigured destination cannot reach instance metadata
or internal services. `AIGOVKIT_OUTBOUND_PRIVATE_HOSTS` is a comma-separated
operator allowlist for approved internal collectors; matching is on the
lower-cased hostname. An unresolvable host is left to the HTTP client, which
fails closed without connecting.

## Connectors and limits

`InventoryConnector.records()` yields typed candidate records. The local JSON
connector validates the entire input before bootstrap writes it. The optional
PostgreSQL verifier returns separate permission evidence for a named role,
schema and ordinary or partitioned table. It reads catalog metadata in a
read-only transaction and distinguishes unknown objects from known objects
with no relevant grants. It covers schema usage and the table privileges
SELECT, INSERT, UPDATE, DELETE, TRUNCATE, REFERENCES and TRIGGER. It does not
evaluate row-level security, column grants, role switching or actual queries.
Operators reconcile this evidence with declarations. The verifier never
writes inventory or alters access. No connector sends data to an LLM.

Version 0.1.0 loads the inventory for each evaluation and relies on an operator
to verify declarations. It supports small inventories. Tenant keys isolate
records at the application layer. Use a separate deployment and database if
you need an infrastructure isolation boundary. Further provider connectors remain
future work.
