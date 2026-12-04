"""Opt-in sample AI systems for demos, training and local evaluation.

The three use cases are fixed and classified by the same engine the register
uses, so one spans the minimal, limited and high tiers without touching the
unacceptable (prohibited practice) tier. Seeding runs only when the bootstrap
command asks for it and skips any pair that already exists, so repeated runs
never duplicate or overwrite records.
"""

from datetime import UTC, datetime

from aigovkit.api import Inventory
from aigovkit.foundation import database_call
from aigovkit.models import Identifier, StrictModel
from aigovkit.risk_engine import (
    RULESET_VERSION,
    UseCaseAnswers,
    assess_use_case,
)
from aigovkit.systems import (
    ASSESSMENT_KIND,
    SYSTEM_KIND,
    SystemDetails,
    derived_sensitivity,
)

# Fixed identity for the bootstrap actor, so seeded rows are attributable in the
# audit log and easy to recognise in the register.
SEED_MEMBER = "sample-seed"


class SampleSystem(StrictModel):
    system_id: Identifier
    assessment_id: Identifier
    answers: UseCaseAnswers
    details: SystemDetails


SAMPLE_SYSTEMS: tuple[SampleSystem, ...] = (
    SampleSystem(
        system_id="sample-code-helper",
        assessment_id="sample-code-helper-assessment",
        answers=UseCaseAnswers(
            system_name="Internal code helper",
            system_kind="internal_model",
            domain="software_engineering",
            domain_detail="Suggests refactors, tests and documentation in the IDE.",
            autonomy="advisory",
            oversight="full_review",
            data_types=["none"],
            affected_persons="employees",
            reach="pilot",
            geography="eu",
            vendor_involved=False,
            vendor_retention="no_vendor_data",
            prohibited_indicators=[],
            interacts_with_people=False,
            generates_synthetic_content=False,
        ),
        details=SystemDetails(
            owner="Developer Platform",
            department="Engineering",
            description="Autocomplete and refactoring suggestions for internal services.",
        ),
    ),
    SampleSystem(
        system_id="sample-support-triage",
        assessment_id="sample-support-triage-assessment",
        answers=UseCaseAnswers(
            system_name="Customer support assistant",
            system_kind="third_party_saas",
            domain="customer_support",
            domain_detail="Classifies tickets and drafts replies for support agents.",
            autonomy="semi_automated",
            oversight="sampling_review",
            data_types=["pii"],
            affected_persons="consumers",
            reach="enterprise",
            geography="eu",
            vendor_involved=True,
            vendor_retention="zero_retention_contract",
            prohibited_indicators=[],
            interacts_with_people=True,
            generates_synthetic_content=True,
        ),
        details=SystemDetails(
            owner="Customer Operations",
            department="Support",
            description=(
                "Triages inbound tickets, drafts replies and routes escalations to "
                "agents."
            ),
            vendor_model="Acme Support Copilot v2",
        ),
    ),
    SampleSystem(
        system_id="sample-cv-screening",
        assessment_id="sample-cv-screening-assessment",
        answers=UseCaseAnswers(
            system_name="CV screening assistant",
            system_kind="third_party_saas",
            domain="hr",
            domain_detail="Ranks applications and shortlists candidates for recruiters.",
            autonomy="semi_automated",
            oversight="none",
            data_types=["pii"],
            affected_persons="employees",
            reach="enterprise",
            geography="eu",
            vendor_involved=True,
            vendor_retention="retains_data",
            prohibited_indicators=[],
            interacts_with_people=False,
            generates_synthetic_content=False,
        ),
        details=SystemDetails(
            owner="Talent Acquisition",
            department="People",
            description=(
                "Scores incoming applications and produces a shortlist without a "
                "review step."
            ),
            vendor_model="Acme Screening Engine v1",
        ),
    ),
)


def seed_ai_systems(store: Inventory) -> int:
    """Insert the missing sample systems and their assessments.

    Each new pair is written in one transaction with the audit actions the API
    uses, so a partially seeded register cannot result. Returns the number of
    systems inserted.
    """
    inserted = 0
    for sample in SAMPLE_SYSTEMS:
        if database_call(store.get_document, SYSTEM_KIND, sample.system_id) is not None:
            continue
        if (
            database_call(store.get_document, ASSESSMENT_KIND, sample.assessment_id)
            is not None
        ):
            continue
        result = assess_use_case(sample.answers)
        now = datetime.now(UTC).isoformat()
        system = {
            "id": sample.system_id,
            "schema_version": 1,
            # Sample rows are marked so operators can find and remove demo data,
            # and attributed to the fixed bootstrap identity used for the audit.
            "sample": True,
            "created_by": SEED_MEMBER,
            "name": sample.answers.system_name,
            "kind": sample.answers.system_kind,
            "description": sample.details.description,
            "owner": sample.details.owner,
            "department": sample.details.department,
            "vendor_model": sample.details.vendor_model,
            "data_sensitivity": sample.details.data_sensitivity
            or derived_sensitivity(sample.answers),
            "risk_tier": result.eu_ai_act_tier,
            "risk_score": result.score,
            "status": result.recommended_status,
            "assessment_id": sample.assessment_id,
            "created_at": now,
            "updated_at": now,
        }
        assessment = {
            "id": sample.assessment_id,
            "schema_version": 1,
            "sample": True,
            "created_by": SEED_MEMBER,
            "ruleset_version": RULESET_VERSION,
            "answers": sample.answers.model_dump(mode="json"),
            "result": result.model_dump(mode="json"),
            "linked_system_id": sample.system_id,
            "created_at": now,
        }
        database_call(
            store.put_documents,
            [
                (
                    ASSESSMENT_KIND,
                    sample.assessment_id,
                    assessment,
                    "ai_assessment.created",
                ),
                (SYSTEM_KIND, sample.system_id, system, "ai_system.created"),
            ],
        )
        inserted += 1
    return inserted
