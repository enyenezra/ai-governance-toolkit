"""Deterministic EU AI Act and NIST-aligned use-case risk classification.

The engine is pure: it takes validated answers and returns a frozen result.
Rules and the weighted score each propose a tier and the higher tier wins, so a
rule never lowers a numerically higher tier and a transparency duty never
downgrades a high-risk system. The score ranks records within a tier and orders
the action plan.
"""

from typing import Literal

from pydantic import Field

from aigovkit.models import Identifier, StrictModel

Jurisdiction = Literal["eu", "us", "uk", "global"]
RiskTier = Literal["unacceptable", "high", "limited", "minimal"]
SystemStatus = Literal["approved", "in_review", "action_required", "blocked"]
Sensitivity = Literal["public", "internal", "confidential", "pii_phi"]
SystemKind = Literal["use_case", "internal_model", "third_party_saas"]

Domain = Literal[
    "hr",
    "healthcare",
    "education",
    "credit_lending",
    "essential_services",
    "law_enforcement_migration",
    "justice",
    "customer_support",
    "marketing_content",
    "software_engineering",
    "other",
]
DataType = Literal[
    "none", "confidential_ip", "pii", "phi", "financial", "biometric", "children"
]
Oversight = Literal["full_review", "sampling_review", "post_hoc_review", "none"]
Autonomy = Literal["advisory", "semi_automated", "fully_automated"]
Reach = Literal["pilot", "departmental", "enterprise", "public"]
AffectedGroup = Literal[
    "employees", "consumers", "minors", "vulnerable", "general_public"
]
Retention = Literal[
    "no_vendor_data", "zero_retention_contract", "retains_data", "unsure"
]
ProhibitedIndicator = Literal[
    "social_scoring",
    "manipulative_technique",
    "vulnerability_exploitation",
    "untargeted_facial_scraping",
    "emotion_work_education",
    "biometric_categorisation_sensitive",
    "predictive_policing_profiling",
    "realtime_remote_biometric_id",
]
FactorId = Literal[
    "domain", "autonomy", "oversight", "data", "affected", "reach", "vendor"
]
ActionCategory = Literal[
    "legal", "security", "privacy", "oversight", "documentation", "operations"
]
ActionTrigger = Literal[
    "domain",
    "autonomy",
    "oversight",
    "data",
    "affected",
    "reach",
    "vendor",
    "prohibition",
    "transparency",
    "baseline",
]
HeatLevel = Literal[1, 2, 3, 4, 5]

RULESET_VERSION = "1.0.0"
WEIGHTS: dict[FactorId, int] = {
    "domain": 20,
    "autonomy": 15,
    "oversight": 15,
    "data": 15,
    "affected": 15,
    "reach": 10,
    "vendor": 10,
}
THRESHOLDS = {"high": 65, "limited": 35}
TIER_RANK: dict[RiskTier, int] = {
    "minimal": 0,
    "limited": 1,
    "high": 2,
    "unacceptable": 3,
}

DOMAIN_PROFILE: dict[Domain, tuple[str, bool]] = {
    "hr": ("Employment and HR decisions (AI Act Annex III)", True),
    "education": ("Education and assessment (Annex III)", True),
    "credit_lending": ("Creditworthiness and lending (Annex III)", True),
    "essential_services": ("Access to essential services (Annex III)", True),
    "law_enforcement_migration": ("Law enforcement or migration (Annex III)", True),
    "justice": ("Justice and democratic processes (Annex III)", True),
    "healthcare": ("Healthcare", False),
    "customer_support": ("Customer support", False),
    "marketing_content": ("Marketing and content", False),
    "software_engineering": ("Software engineering", False),
    "other": ("Other or unclassified", False),
}
LEVELS: dict[str, dict[str, int]] = {
    "autonomy": {"advisory": 0, "semi_automated": 2, "fully_automated": 3},
    "oversight": {
        "full_review": 0,
        "sampling_review": 1,
        "post_hoc_review": 2,
        "none": 3,
    },
    "reach": {"pilot": 0, "departmental": 1, "enterprise": 2, "public": 3},
    "affected": {
        "employees": 2,
        "consumers": 1,
        "minors": 3,
        "vulnerable": 3,
        "general_public": 1,
    },
}


class UseCaseAnswers(StrictModel):
    system_name: str = Field(min_length=1, max_length=120)
    system_kind: SystemKind
    domain: Domain
    domain_detail: str = Field(default="", max_length=500)
    autonomy: Autonomy
    oversight: Oversight
    data_types: list[DataType] = Field(default_factory=list, max_length=7)
    affected_persons: AffectedGroup
    reach: Reach
    geography: Jurisdiction
    vendor_involved: bool
    vendor_retention: Retention
    prohibited_indicators: list[ProhibitedIndicator] = Field(
        default_factory=list, max_length=8
    )
    interacts_with_people: bool
    generates_synthetic_content: bool


class FactorScore(StrictModel):
    factor: FactorId
    label: str
    weight: int = Field(ge=0, le=100)
    level: int = Field(ge=0, le=3)
    points: float = Field(ge=0, le=100)
    note: str


class ActionItem(StrictModel):
    id: Identifier
    title: str
    detail: str
    category: ActionCategory
    required: bool
    trigger: ActionTrigger
    framework_ref: str | None = None


class RiskResult(StrictModel):
    ruleset_version: Literal["1.0.0"] = RULESET_VERSION
    eu_ai_act_tier: RiskTier
    prohibited_practice: bool
    impact: HeatLevel
    likelihood: HeatLevel
    score: int = Field(ge=0, le=100)
    recommended_status: SystemStatus
    factor_breakdown: list[FactorScore]
    required_actions: list[ActionItem]
    rationale: list[str]
    assumptions: list[str]


class ActionTemplate(StrictModel):
    id: Identifier
    title: str
    detail: str
    category: ActionCategory
    framework_ref: str | None = None


ACTION_CATALOG: dict[str, ActionTemplate] = {
    spec.id: spec
    for spec in (
        ActionTemplate(
            id="do_not_proceed",
            title="Do not proceed",
            detail=(
                "Stop the proposal. A prohibited or exception-limited practice "
                "indicator applies; escalate to legal before any pilot or purchase."
            ),
            category="legal",
            framework_ref="AI Act Art. 5",
        ),
        ActionTemplate(
            id="legal_review",
            title="Obtain legal review",
            detail=(
                "Record a qualified legal opinion on applicability, exceptions and "
                "the decision to proceed or stop."
            ),
            category="legal",
        ),
        ActionTemplate(
            id="dpia",
            title="Complete a data protection impact assessment",
            detail=(
                "Assess necessity, proportionality and mitigations for personal or "
                "sensitive data before processing begins."
            ),
            category="privacy",
            framework_ref="GDPR Art. 35",
        ),
        ActionTemplate(
            id="data_protection_review",
            title="Review data protection controls",
            detail=(
                "Verify lawful basis, minimisation, retention and deletion for the "
                "data flows the system introduces."
            ),
            category="privacy",
            framework_ref="GDPR Art. 5",
        ),
        ActionTemplate(
            id="bias_testing",
            title="Test for bias and fairness",
            detail=(
                "Evaluate performance across affected groups, record results and "
                "define remediation thresholds before release."
            ),
            category="oversight",
            framework_ref="NIST AI RMF Measure",
        ),
        ActionTemplate(
            id="conformity_assessment",
            title="Complete a conformity assessment",
            detail=(
                "Assemble the technical documentation and assess the system against "
                "the high-risk requirements before placing it in service."
            ),
            category="documentation",
            framework_ref="AI Act Art. 43",
        ),
        ActionTemplate(
            id="eu_db_registration",
            title="Register in the EU database",
            detail=(
                "Register the high-risk system in the EU database before deployment "
                "where the provider obligation applies."
            ),
            category="documentation",
            framework_ref="AI Act Art. 49",
        ),
        ActionTemplate(
            id="technical_documentation",
            title="Maintain technical documentation",
            detail=(
                "Keep design, data, training, testing and risk-management records "
                "current and available to reviewers."
            ),
            category="documentation",
            framework_ref="AI Act Annex IV",
        ),
        ActionTemplate(
            id="human_oversight_protocol",
            title="Define a human oversight protocol",
            detail=(
                "Assign named reviewers, intervention points and escalation paths "
                "for automated decisions."
            ),
            category="oversight",
            framework_ref="AI Act Art. 14",
        ),
        ActionTemplate(
            id="approval_gate",
            title="Add an approval gate",
            detail=(
                "Block production use until a named human records an approval "
                "decision for the assessed scope."
            ),
            category="operations",
        ),
        ActionTemplate(
            id="clinical_validation",
            title="Obtain clinical validation",
            detail=(
                "Validate the system in the intended clinical setting with "
                "qualified reviewers before use."
            ),
            category="oversight",
            framework_ref="NIST AI RMF Measure",
        ),
        ActionTemplate(
            id="transparency_notice",
            title="Publish a transparency notice",
            detail=(
                "Tell affected people that they are interacting with an AI system "
                "and explain the limits of its role."
            ),
            category="documentation",
            framework_ref="AI Act Art. 50",
        ),
        ActionTemplate(
            id="ai_content_label",
            title="Label synthetic content",
            detail=(
                "Mark generated text, images, audio or video as artificially "
                "generated in a machine-readable and human-visible way."
            ),
            category="documentation",
            framework_ref="AI Act Art. 50",
        ),
        ActionTemplate(
            id="vendor_zero_retention",
            title="Verify vendor zero-retention terms",
            detail=(
                "Obtain contractual evidence that inputs are not retained or used "
                "for model training, or stop sending data."
            ),
            category="security",
            framework_ref="CTRL-DATA",
        ),
        ActionTemplate(
            id="executive_signoff",
            title="Obtain executive sign-off",
            detail=(
                "Record a business owner decision to accept the residual risk and "
                "the review date."
            ),
            category="oversight",
        ),
        ActionTemplate(
            id="acceptable_use_ack",
            title="Acknowledge the acceptable use policy",
            detail=(
                "Record that the owning team accepted the current AI acceptable use "
                "policy."
            ),
            category="operations",
            framework_ref="CTRL-INVENTORY",
        ),
        ActionTemplate(
            id="logging_enabled",
            title="Enable activity logging",
            detail=(
                "Retain prompts, outputs and decisions needed for monitoring and "
                "incident reconstruction."
            ),
            category="security",
            framework_ref="OWASP LLM10",
        ),
        ActionTemplate(
            id="incident_channel",
            title="Register an incident channel",
            detail=(
                "Record the escalation contact and severity process for AI incidents "
                "affecting this system."
            ),
            category="operations",
            framework_ref="CTRL-INCIDENT",
        ),
    )
}


def _clamp_level(value: int) -> int:
    return max(0, min(3, value))


def _points(weight: int, level: int) -> float:
    return round(weight * _clamp_level(level) / 3, 1)


def _heat(value: float) -> int:
    return max(1, min(5, int(1 + value * 4 + 0.5)))


def _action(action_id: str, trigger: ActionTrigger) -> ActionItem:
    spec = ACTION_CATALOG[action_id]
    return ActionItem(
        id=spec.id,
        title=spec.title,
        detail=spec.detail,
        category=spec.category,
        required=True,
        trigger=trigger,
        framework_ref=spec.framework_ref,
    )


def _build_actions(
    answers: UseCaseAnswers,
    *,
    prohibited: bool,
    annex_iii: bool,
    clinical: bool,
    no_oversight: bool,
    personal_data: bool,
    sensitive_data: bool,
    transparency: bool,
    score: int,
) -> list[ActionItem]:
    chosen: list[ActionItem] = []

    def add(action_id: str, trigger: ActionTrigger) -> None:
        if all(item.id != action_id for item in chosen):
            chosen.append(_action(action_id, trigger))

    if prohibited:
        add("do_not_proceed", "prohibition")
        add("legal_review", "prohibition")
    if annex_iii:
        add("conformity_assessment", "domain")
        add("bias_testing", "domain")
        add("eu_db_registration", "domain")
        add("technical_documentation", "domain")
        add("human_oversight_protocol", "domain")
    if clinical:
        add("dpia", "domain")
        add("clinical_validation", "domain")
        add("bias_testing", "domain")
        add("human_oversight_protocol", "domain")
    if no_oversight:
        add("human_oversight_protocol", "oversight")
        add("approval_gate", "oversight")
    if personal_data or sensitive_data:
        add("dpia", "data")
    if sensitive_data:
        add("data_protection_review", "data")
    if transparency:
        add("transparency_notice", "transparency")
    if answers.generates_synthetic_content:
        add("ai_content_label", "transparency")
    if answers.vendor_involved and answers.vendor_retention in {
        "retains_data",
        "unsure",
    }:
        add("vendor_zero_retention", "vendor")
        if answers.vendor_retention == "unsure":
            add("legal_review", "vendor")
    if score >= THRESHOLDS["high"]:
        add("executive_signoff", "baseline")
    add("acceptable_use_ack", "baseline")
    add("logging_enabled", "baseline")
    add("incident_channel", "baseline")
    return chosen


def assess_use_case(answers: UseCaseAnswers) -> RiskResult:
    factors: list[FactorScore] = []
    levels: dict[FactorId, int] = {}

    def add(factor: FactorId, label: str, weight: int, level: int, note: str) -> None:
        clamped = _clamp_level(level)
        levels[factor] = clamped
        factors.append(
            FactorScore(
                factor=factor,
                label=label,
                weight=weight,
                level=clamped,
                points=_points(weight, clamped),
                note=note,
            )
        )

    domain_label, annex_iii = DOMAIN_PROFILE[answers.domain]
    data_types = set(answers.data_types)
    has_data = bool(data_types - {"none"})
    sensitive = bool(data_types & {"phi", "biometric", "children"})
    personal = bool(data_types & {"pii", "phi", "biometric", "children"})
    pii_like = bool(data_types & {"pii", "financial"})

    add(
        "domain",
        "Use-case domain",
        WEIGHTS["domain"],
        3 if annex_iii else 0,
        domain_label,
    )
    add(
        "autonomy",
        "Decision autonomy",
        WEIGHTS["autonomy"],
        LEVELS["autonomy"][answers.autonomy],
        f"Autonomy: {answers.autonomy.replace('_', ' ')}",
    )
    add(
        "oversight",
        "Human oversight",
        WEIGHTS["oversight"],
        LEVELS["oversight"][answers.oversight],
        f"Oversight: {answers.oversight.replace('_', ' ')}",
    )
    data_level = 0 if not has_data else 3 if sensitive else 2 if pii_like else 1
    add(
        "data",
        "Data sensitivity",
        WEIGHTS["data"],
        data_level,
        "Data: " + (", ".join(sorted(data_types)) if has_data else "none declared"),
    )
    add(
        "affected",
        "Affected persons",
        WEIGHTS["affected"],
        LEVELS["affected"][answers.affected_persons],
        f"Affected: {answers.affected_persons.replace('_', ' ')}",
    )
    add(
        "reach",
        "Reach and scale",
        WEIGHTS["reach"],
        LEVELS["reach"][answers.reach],
        f"Reach: {answers.reach}",
    )
    vendor_level = 0
    if answers.vendor_involved:
        vendor_level = {
            "no_vendor_data": 0,
            "zero_retention_contract": 1,
            "unsure": 2,
            "retains_data": 3,
        }[answers.vendor_retention]
    add(
        "vendor",
        "Vendor data control",
        WEIGHTS["vendor"],
        vendor_level,
        (
            f"Vendor retention: {answers.vendor_retention.replace('_', ' ')}"
            if answers.vendor_involved
            else "No external vendor"
        ),
    )

    score = round(sum(item.points for item in factors))
    prohibited = bool(answers.prohibited_indicators)
    no_oversight = answers.oversight == "none" or (
        answers.autonomy == "fully_automated" and answers.oversight == "post_hoc_review"
    )
    sensitive_at_scale = sensitive and answers.reach != "pilot"
    clinical = answers.domain == "healthcare" and "phi" in data_types
    transparency = answers.interacts_with_people or answers.generates_synthetic_content
    high_risk_rule = annex_iii or clinical or no_oversight or sensitive_at_scale

    # Rule and score each propose a tier; the higher one wins so that a
    # transparency duty can never downgrade a numerically high-risk system.
    rule_tier: RiskTier = (
        "unacceptable"
        if prohibited
        else "high"
        if high_risk_rule
        else "limited"
        if transparency
        else "minimal"
    )
    score_tier: RiskTier = (
        "high"
        if score >= THRESHOLDS["high"]
        else "limited"
        if score >= THRESHOLDS["limited"]
        else "minimal"
    )
    tier: RiskTier = max((rule_tier, score_tier), key=TIER_RANK.__getitem__)

    norm = {key: value / 3 for key, value in levels.items()}
    impact = (
        5
        if prohibited
        else _heat(0.4 * norm["domain"] + 0.3 * norm["affected"] + 0.3 * norm["data"])
    )
    likelihood = (
        5
        if prohibited
        else _heat(
            0.3 * norm["autonomy"]
            + 0.3 * norm["oversight"]
            + 0.25 * norm["reach"]
            + 0.15 * norm["vendor"]
        )
    )

    rationale = []
    if prohibited:
        rationale.append(
            "Prohibited practice indicator(s): "
            + ", ".join(answers.prohibited_indicators)
            + " (AI Act Art. 5)."
        )
    if annex_iii:
        rationale.append(f"{domain_label} is an Annex III high-risk area.")
    if clinical:
        rationale.append("PHI in a clinical context is safety-critical.")
    if no_oversight:
        rationale.append("Automated decisions lack meaningful human oversight.")
    if sensitive_at_scale:
        rationale.append("Sensitive personal data is processed beyond pilot scale.")
    if transparency:
        rationale.append(
            "Transparency duty applies because people interact with the system or "
            "consume synthetic content."
        )
    rationale.append(f"Exposure score {score}/100 from weighted factors; tier {tier}.")

    recommended_status: SystemStatus = (
        "blocked"
        if tier == "unacceptable"
        else "action_required"
        if tier == "high"
        else "in_review"
    )

    return RiskResult(
        eu_ai_act_tier=tier,
        prohibited_practice=prohibited,
        impact=impact,
        likelihood=likelihood,
        score=score,
        recommended_status=recommended_status,
        factor_breakdown=factors,
        required_actions=_build_actions(
            answers,
            prohibited=prohibited,
            annex_iii=annex_iii,
            clinical=clinical,
            no_oversight=no_oversight,
            personal_data=personal,
            sensitive_data=sensitive,
            transparency=transparency,
            score=score,
        ),
        rationale=rationale,
        assumptions=(
            ["Vendor data-retention terms are unconfirmed."]
            if answers.vendor_retention == "unsure"
            else []
        ),
    )
