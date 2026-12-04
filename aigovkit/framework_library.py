"""Curated public AI-governance library with plain-English summaries.

Content is paraphrase plus citation. It is not legal advice; every entry keeps
its source URL and version label so reviewers can check the current text.
ISO/IEC 42001 is described from its public overview only, not the paywalled text.
"""

from typing import Annotated, Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import Field, StringConstraints

from aigovkit.models import Identifier, StrictModel
from aigovkit.risk_engine import Jurisdiction, RiskTier
from aigovkit.tenancy import authenticate

DocType = Literal["law", "framework", "security_standard"]
DocStatus = Literal["current", "rescinded", "draft"]
Date = Annotated[str, StringConstraints(pattern=r"^\d{4}-\d{2}-\d{2}$")]
Url = Annotated[str, StringConstraints(pattern=r"^https://")]

LIBRARY_VERSION = "1.0.0"
DISCLAIMER = (
    "Summaries are paraphrased for triage and require review against the "
    "current official text before reliance."
)


class Requirement(StrictModel):
    id: Identifier
    text: str = Field(min_length=1, max_length=400)
    ref: str = Field(min_length=1, max_length=80)


class ChecklistItem(StrictModel):
    id: Identifier
    label: str = Field(min_length=1, max_length=240)
    requirement_id: Identifier | None = None
    evidence_hint: str | None = Field(default=None, max_length=240)


class FrameworkDoc(StrictModel):
    id: Identifier
    slug: Identifier
    title: str = Field(min_length=1, max_length=160)
    issuer: str = Field(min_length=1, max_length=120)
    jurisdiction: Jurisdiction
    doc_type: DocType
    risk_categories: list[RiskTier] = Field(min_length=1, max_length=4)
    version_label: str = Field(min_length=1, max_length=80)
    effective_date: Date | None = None
    status: DocStatus
    summary: str = Field(min_length=1, max_length=1200)
    requirements: list[Requirement] = Field(min_length=1, max_length=12)
    checklist: list[ChecklistItem] = Field(min_length=1, max_length=16)
    source_url: Url
    tags: list[str] = Field(default_factory=list, max_length=12)
    note: str | None = Field(default=None, max_length=400)


DOCUMENTS: tuple[FrameworkDoc, ...] = (
    FrameworkDoc(
        id="eu-ai-act",
        slug="eu-ai-act",
        title="EU Artificial Intelligence Act",
        issuer="European Union",
        jurisdiction="eu",
        doc_type="law",
        risk_categories=["unacceptable", "high", "limited", "minimal"],
        version_label="Regulation (EU) 2024/1689",
        effective_date="2024-08-01",
        status="current",
        summary=(
            "The EU's horizontal AI law. It bans a short list of practices, imposes "
            "obligations on providers and deployers of high-risk systems, requires "
            "transparency where people interact with AI or see synthetic content, "
            "and leaves minimal-risk systems largely unregulated. Obligations apply "
            "in stages, so confirm the timeline that applies to your system."
        ),
        requirements=[
            Requirement(
                id="eu-act-art-5",
                text="Do not deploy prohibited practices such as social scoring, "
                "manipulative techniques, untargeted facial-image scraping, or "
                "emotion recognition in workplaces and education.",
                ref="Art. 5",
            ),
            Requirement(
                id="eu-act-risk-management",
                text="Operate a risk-management system across the lifecycle of each "
                "high-risk system.",
                ref="Art. 9",
            ),
            Requirement(
                id="eu-act-data-governance",
                text="Apply data governance, quality and bias checks to training, "
                "validation and test datasets.",
                ref="Art. 10",
            ),
            Requirement(
                id="eu-act-oversight",
                text="Design effective human oversight with named reviewers and the "
                "ability to intervene or stop the system.",
                ref="Art. 14",
            ),
            Requirement(
                id="eu-act-transparency",
                text="Tell people when they interact with AI and label synthetic "
                "content, subject to exceptions.",
                ref="Art. 50",
            ),
            Requirement(
                id="eu-act-docs",
                text="Maintain technical documentation, logging and post-market "
                "monitoring for high-risk systems.",
                ref="Art. 11-12, 72",
            ),
        ],
        checklist=[
            ChecklistItem(
                id="eu-check-1",
                label="Screen the use case against the Article 5 prohibitions.",
                requirement_id="eu-act-art-5",
                evidence_hint="Screening record with reviewer and date.",
            ),
            ChecklistItem(
                id="eu-check-2",
                label="Classify the system against Annex III and record the basis.",
                requirement_id="eu-act-risk-management",
                evidence_hint="Classification note linked to the inventory record.",
            ),
            ChecklistItem(
                id="eu-check-3",
                label="Document datasets, provenance and known limitations.",
                requirement_id="eu-act-data-governance",
                evidence_hint="Dataset register and model card.",
            ),
            ChecklistItem(
                id="eu-check-4",
                label="Assign named human reviewers and intervention points.",
                requirement_id="eu-act-oversight",
                evidence_hint="Oversight protocol with named roles.",
            ),
            ChecklistItem(
                id="eu-check-5",
                label="Publish disclosures and synthetic-content labels.",
                requirement_id="eu-act-transparency",
                evidence_hint="Live notice and captured screenshots.",
            ),
            ChecklistItem(
                id="eu-check-6",
                label="Keep technical documentation and logs current.",
                requirement_id="eu-act-docs",
                evidence_hint="Document index with review dates.",
            ),
        ],
        source_url="https://eur-lex.europa.eu/eli/reg/2024/1689/oj",
        tags=["ai-act", "high-risk", "prohibited-practices", "transparency"],
        note="Application is staged; verify which obligations are in force now.",
    ),
    FrameworkDoc(
        id="nist-ai-rmf",
        slug="nist-ai-rmf",
        title="NIST AI Risk Management Framework 1.0",
        issuer="NIST",
        jurisdiction="us",
        doc_type="framework",
        risk_categories=["unacceptable", "high", "limited", "minimal"],
        version_label="AI RMF 1.0",
        effective_date="2023-01-26",
        status="current",
        summary=(
            "A voluntary US framework for managing AI risk across four functions: "
            "Govern, Map, Measure and Manage. It defines trustworthiness "
            "characteristics and expects documented context, testing and treatment "
            "decisions rather than a single risk score. It is widely used as the "
            "operating model behind enterprise AI governance programmes."
        ),
        requirements=[
            Requirement(
                id="nist-govern",
                text="Establish accountability, policies and a risk culture for AI.",
                ref="GOVERN",
            ),
            Requirement(
                id="nist-map",
                text="Define purpose, context, affected stakeholders and assumptions "
                "before deployment.",
                ref="MAP",
            ),
            Requirement(
                id="nist-measure",
                text="Test and monitor the system against defined trustworthiness "
                "characteristics.",
                ref="MEASURE",
            ),
            Requirement(
                id="nist-manage",
                text="Prioritise, treat and monitor residual risks with named owners.",
                ref="MANAGE",
            ),
        ],
        checklist=[
            ChecklistItem(
                id="nist-check-1",
                label="Assign an accountable owner and review cadence.",
                requirement_id="nist-govern",
                evidence_hint="Owner recorded in the AI system register.",
            ),
            ChecklistItem(
                id="nist-check-2",
                label="Document intended use, users and affected groups.",
                requirement_id="nist-map",
                evidence_hint="Use-case statement and data-flow sketch.",
            ),
            ChecklistItem(
                id="nist-check-3",
                label="Define test metrics for accuracy, bias, robustness and privacy.",
                requirement_id="nist-measure",
                evidence_hint="Test plan and results.",
            ),
            ChecklistItem(
                id="nist-check-4",
                label="Record risk treatment and residual-risk approval.",
                requirement_id="nist-manage",
                evidence_hint="Decision log with approver.",
            ),
        ],
        source_url="https://www.nist.gov/itl/ai-risk-management-framework",
        tags=["nist", "risk-management", "governance", "voluntary"],
    ),
    FrameworkDoc(
        id="nist-genai-profile",
        slug="nist-genai-profile",
        title="NIST Generative AI Profile (AI 600-1)",
        issuer="NIST",
        jurisdiction="us",
        doc_type="framework",
        risk_categories=["unacceptable", "high", "limited", "minimal"],
        version_label="NIST AI 600-1",
        effective_date="2024-07-26",
        status="current",
        summary=(
            "A cross-sector profile that extends the AI RMF to generative AI. It "
            "names risks such as confabulation, data leakage, harmful content, "
            "intellectual-property exposure and information integrity, and suggests "
            "actions mapped to the RMF functions. Useful as the testing checklist "
            "for LLM and agent deployments."
        ),
        requirements=[
            Requirement(
                id="genai-risks",
                text="Assess the generative-AI-specific risks that apply to the "
                "intended use, including confabulation and harmful content.",
                ref="Section 2",
            ),
            Requirement(
                id="genai-actions",
                text="Apply suggested actions under Govern, Map, Measure and Manage "
                "and record the decisions.",
                ref="Section 3",
            ),
            Requirement(
                id="genai-evaluation",
                text="Evaluate the system before release and after material changes.",
                ref="MEASURE",
            ),
        ],
        checklist=[
            ChecklistItem(
                id="genai-check-1",
                label="List the generative risk categories that apply.",
                requirement_id="genai-risks",
                evidence_hint="Risk register extract.",
            ),
            ChecklistItem(
                id="genai-check-2",
                label="Add prompt-injection and data-leakage tests.",
                requirement_id="genai-evaluation",
                evidence_hint="Red-team report and retest date.",
            ),
            ChecklistItem(
                id="genai-check-3",
                label="Record human review for high-impact outputs.",
                requirement_id="genai-actions",
                evidence_hint="Oversight protocol.",
            ),
            ChecklistItem(
                id="genai-check-4",
                label="Monitor for drift and harmful output after release.",
                requirement_id="genai-evaluation",
                evidence_hint="Monitoring dashboard owner.",
            ),
        ],
        source_url="https://doi.org/10.6028/NIST.AI.600-1",
        tags=["nist", "generative-ai", "llm", "evaluation"],
    ),
    FrameworkDoc(
        id="owasp-llm-top-10",
        slug="owasp-llm-top-10",
        title="OWASP Top 10 for LLM Applications",
        issuer="OWASP Foundation",
        jurisdiction="global",
        doc_type="security_standard",
        risk_categories=["high", "limited", "minimal"],
        version_label="2025 edition",
        status="current",
        summary=(
            "A security-focused list of the most common LLM application risks: "
            "prompt injection, sensitive information disclosure, supply chain, data "
            "and model poisoning, improper output handling, excessive agency, system "
            "prompt leakage, embedding weaknesses, misinformation and unbounded "
            "consumption. Each entry includes preventive controls suitable for "
            "design review and testing."
        ),
        requirements=[
            Requirement(
                id="owasp-llm01",
                text="Treat model input as untrusted and separate instructions from "
                "data.",
                ref="LLM01 Prompt Injection",
            ),
            Requirement(
                id="owasp-llm02",
                text="Prevent sensitive information from entering prompts, logs or "
                "outputs.",
                ref="LLM02 Sensitive Information Disclosure",
            ),
            Requirement(
                id="owasp-llm06",
                text="Limit agent permissions and require approval for high-impact "
                "actions.",
                ref="LLM06 Excessive Agency",
            ),
            Requirement(
                id="owasp-llm10",
                text="Bound consumption and monitor for abnormal usage.",
                ref="LLM10 Unbounded Consumption",
            ),
        ],
        checklist=[
            ChecklistItem(
                id="owasp-check-1",
                label="Run prompt-injection tests against every tool and retriever.",
                requirement_id="owasp-llm01",
                evidence_hint="Test cases and results.",
            ),
            ChecklistItem(
                id="owasp-check-2",
                label="Verify logging redaction and data-retention settings.",
                requirement_id="owasp-llm02",
                evidence_hint="Configuration evidence.",
            ),
            ChecklistItem(
                id="owasp-check-3",
                label="Scope agent tools to declared permissions.",
                requirement_id="owasp-llm06",
                evidence_hint="Permission matrix.",
            ),
            ChecklistItem(
                id="owasp-check-4",
                label="Set rate limits and cost alerts.",
                requirement_id="owasp-llm10",
                evidence_hint="Gateway configuration.",
            ),
            ChecklistItem(
                id="owasp-check-5",
                label="Review the model and dependency supply chain.",
                requirement_id="owasp-llm06",
                evidence_hint="Vendor and dependency inventory.",
            ),
        ],
        source_url="https://genai.owasp.org/llm-top-10/",
        tags=["owasp", "security", "llm", "prompt-injection"],
        note="Verify the current category list against the published edition.",
    ),
    FrameworkDoc(
        id="iso-iec-42001",
        slug="iso-iec-42001",
        title="ISO/IEC 42001 AI Management System",
        issuer="ISO/IEC",
        jurisdiction="global",
        doc_type="framework",
        risk_categories=["unacceptable", "high", "limited", "minimal"],
        version_label="ISO/IEC 42001:2023",
        effective_date="2023-12-18",
        status="current",
        summary=(
            "A certifiable management-system standard for AI. It follows the "
            "Plan-Do-Check-Act pattern used by ISO/IEC 27001 and expects an AI policy, "
            "roles, risk assessment, operational controls, supplier management and "
            "continual improvement. This entry describes the public overview only; "
            "the standard text is licensed by ISO."
        ),
        requirements=[
            Requirement(
                id="iso-context",
                text="Define the organisation context, scope and interested parties "
                "for the AI management system.",
                ref="Clause 4",
            ),
            Requirement(
                id="iso-leadership",
                text="Assign leadership, an AI policy and documented responsibilities.",
                ref="Clause 5",
            ),
            Requirement(
                id="iso-risk",
                text="Maintain an AI risk assessment and treatment process.",
                ref="Clause 6",
            ),
            Requirement(
                id="iso-operation",
                text="Operate controls, manage suppliers and retain evidence.",
                ref="Clause 8",
            ),
            Requirement(
                id="iso-improve",
                text="Monitor, audit and improve the management system.",
                ref="Clause 9-10",
            ),
        ],
        checklist=[
            ChecklistItem(
                id="iso-check-1",
                label="Approve an AI policy with named owners.",
                requirement_id="iso-leadership",
                evidence_hint="Signed policy and approval record.",
            ),
            ChecklistItem(
                id="iso-check-2",
                label="Keep an AI risk assessment and treatment plan.",
                requirement_id="iso-risk",
                evidence_hint="Risk register with review dates.",
            ),
            ChecklistItem(
                id="iso-check-3",
                label="Record supplier due diligence for AI providers.",
                requirement_id="iso-operation",
                evidence_hint="Vendor questionnaire and assessment.",
            ),
            ChecklistItem(
                id="iso-check-4",
                label="Run internal audits and management review.",
                requirement_id="iso-improve",
                evidence_hint="Audit report and corrective actions.",
            ),
        ],
        source_url="https://www.iso.org/standard/42001",
        tags=["iso", "management-system", "certification"],
        note="Public overview only; the full standard is paywalled.",
    ),
    FrameworkDoc(
        id="us-eo-14110",
        slug="us-eo-14110",
        title="US Executive Order 14110 on Safe, Secure and Trustworthy AI",
        issuer="Executive Office of the President",
        jurisdiction="us",
        doc_type="law",
        risk_categories=["high", "limited", "minimal"],
        version_label="EO 14110",
        effective_date="2023-10-30",
        status="rescinded",
        summary=(
            "A 2023 executive order that directed federal agencies to set AI safety, "
            "security and reporting expectations, including compute-threshold "
            "reporting and guidance for high-impact uses. It was rescinded in "
            "January 2025, so it is included as historical context rather than a "
            "current obligation. Check the orders and agency guidance now in force."
        ),
        requirements=[
            Requirement(
                id="eo-safety",
                text="Evaluate safety and security testing for frontier-scale models.",
                ref="Section 4",
            ),
            Requirement(
                id="eo-equity",
                text="Assess civil-rights and equity impacts for high-impact uses.",
                ref="Section 7",
            ),
            Requirement(
                id="eo-reporting",
                text="Preserve records of red-teaming and significant model changes.",
                ref="Section 4.2",
            ),
        ],
        checklist=[
            ChecklistItem(
                id="eo-check-1",
                label="Confirm which successor guidance applies today.",
                requirement_id="eo-safety",
                evidence_hint="Legal review note with date.",
            ),
            ChecklistItem(
                id="eo-check-2",
                label="Keep evaluation evidence for high-impact uses.",
                requirement_id="eo-reporting",
                evidence_hint="Test reports retained with the system record.",
            ),
            ChecklistItem(
                id="eo-check-3",
                label="Record a civil-rights and equity impact review for high-impact uses.",
                requirement_id="eo-equity",
                evidence_hint="Impact assessment with reviewer and date.",
            ),
            ChecklistItem(
                id="eo-check-4",
                label="Confirm which compute and reporting thresholds still apply.",
                requirement_id="eo-safety",
                evidence_hint="Legal note listing duties that survived rescission.",
            ),
        ],
        source_url="https://www.federalregister.gov/documents/2023/11/01/2023-24283/safe-secure-and-trustworthy-development-and-use-of-artificial-intelligence",
        tags=["us", "executive-order", "historical"],
        note="Rescinded in January 2025; retained for historical reference only.",
    ),
    FrameworkDoc(
        id="uk-ico-ai-guidance",
        slug="uk-ico-ai-guidance",
        title="UK ICO Guidance on AI and Data Protection",
        issuer="Information Commissioner's Office",
        jurisdiction="uk",
        doc_type="framework",
        risk_categories=["high", "limited", "minimal"],
        version_label="Guidance with 2024 updates",
        status="current",
        summary=(
            "Practical UK GDPR guidance for AI developers and deployers. It explains "
            "how to apply lawful basis, transparency, accuracy, data minimisation and "
            "security to AI, and when a data protection impact assessment is "
            "expected. It is guidance rather than a new statute, but regulators treat "
            "it as the expected interpretation of UK data-protection law."
        ),
        requirements=[
            Requirement(
                id="uk-lawful-basis",
                text="Identify and record a lawful basis for each processing purpose.",
                ref="UK GDPR Art. 6",
            ),
            Requirement(
                id="uk-dpia",
                text="Complete a DPIA for high-risk processing, including many AI "
                "uses involving personal data.",
                ref="UK GDPR Art. 35",
            ),
            Requirement(
                id="uk-transparency",
                text="Explain AI processing and decisions in clear, accessible terms.",
                ref="UK GDPR Art. 13-14",
            ),
            Requirement(
                id="uk-accuracy",
                text="Take reasonable steps to keep personal data accurate and "
                "address statistical accuracy in AI outputs.",
                ref="UK GDPR Art. 5(1)(d)",
            ),
            Requirement(
                id="uk-rights",
                text="Support access, objection and human-review rights for automated "
                "decisions.",
                ref="UK GDPR Art. 15, 21-22",
            ),
        ],
        checklist=[
            ChecklistItem(
                id="uk-check-1",
                label="Record the lawful basis and purpose for each data flow.",
                requirement_id="uk-lawful-basis",
                evidence_hint="Processing record.",
            ),
            ChecklistItem(
                id="uk-check-2",
                label="Screen for DPIA triggers and complete one where required.",
                requirement_id="uk-dpia",
                evidence_hint="DPIA with sign-off.",
            ),
            ChecklistItem(
                id="uk-check-3",
                label="Publish a clear AI privacy notice.",
                requirement_id="uk-transparency",
                evidence_hint="Live notice URL.",
            ),
            ChecklistItem(
                id="uk-check-4",
                label="Test accuracy claims and document limitations.",
                requirement_id="uk-accuracy",
                evidence_hint="Evaluation summary.",
            ),
            ChecklistItem(
                id="uk-check-5",
                label="Define the human-review route for contested decisions.",
                requirement_id="uk-rights",
                evidence_hint="Contact route and SLA.",
            ),
        ],
        source_url="https://ico.org.uk/for-organisations/uk-gdpr-guidance-and-resources/artificial-intelligence/",
        tags=["uk", "gdpr", "ico", "privacy"],
    ),
)

BY_SLUG = {doc.slug: doc for doc in DOCUMENTS}


class FrameworkSummary(StrictModel):
    id: Identifier
    slug: Identifier
    title: str
    issuer: str
    jurisdiction: Jurisdiction
    doc_type: DocType
    risk_categories: list[RiskTier]
    version_label: str
    effective_date: Date | None
    status: DocStatus
    summary: str
    source_url: Url
    tags: list[str]
    requirement_count: int
    checklist_count: int
    note: str | None


def summarise(doc: FrameworkDoc) -> FrameworkSummary:
    return FrameworkSummary(
        id=doc.id,
        slug=doc.slug,
        title=doc.title,
        issuer=doc.issuer,
        jurisdiction=doc.jurisdiction,
        doc_type=doc.doc_type,
        risk_categories=doc.risk_categories,
        version_label=doc.version_label,
        effective_date=doc.effective_date,
        status=doc.status,
        summary=doc.summary,
        source_url=doc.source_url,
        tags=doc.tags,
        requirement_count=len(doc.requirements),
        checklist_count=len(doc.checklist),
        note=doc.note,
    )


def matches(doc: FrameworkDoc, query: str) -> bool:
    needle = query.casefold()
    haystack = " ".join(
        [doc.title, doc.issuer, doc.summary, doc.jurisdiction, doc.doc_type, *doc.tags]
    ).casefold()
    return needle in haystack


router = APIRouter(prefix="/v1", dependencies=[Depends(authenticate)])


@router.get("/framework-library")
def library(
    jurisdiction: Jurisdiction | None = None,
    doc_type: DocType | None = None,
    risk_category: RiskTier | None = None,
    q: Annotated[str | None, StringConstraints(max_length=120)] = None,
) -> dict:
    items = [
        doc
        for doc in DOCUMENTS
        if (jurisdiction is None or doc.jurisdiction == jurisdiction)
        and (doc_type is None or doc.doc_type == doc_type)
        and (risk_category is None or risk_category in doc.risk_categories)
        and (q is None or not q.strip() or matches(doc, q))
    ]
    return {
        "library_version": LIBRARY_VERSION,
        "disclaimer": DISCLAIMER,
        "count": len(items),
        "documents": [summarise(doc).model_dump(mode="json") for doc in items],
    }


@router.get("/framework-library/{slug}")
def document(slug: str) -> dict:
    doc = BY_SLUG.get(slug)
    if doc is None:
        raise HTTPException(404, "Framework document not found.")
    return {
        "library_version": LIBRARY_VERSION,
        "disclaimer": DISCLAIMER,
        "document": doc.model_dump(mode="json"),
    }
